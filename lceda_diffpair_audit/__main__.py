"""Command-line entry point for the routing audit."""

import argparse
import json
import os
import shutil
import subprocess
import sys

from .core import DEFAULT_PAD_LIMIT_MM, audit_pair
from .batch import ENDPOINT_KEYS, compare_scans, load_pair_manifest, scan_snapshot
from .report import (
    render_comparison_markdown,
    render_markdown,
    render_scan_markdown,
)


def _endpoint_arguments(parser):
    parser.add_argument("--positive-start", required=True)
    parser.add_argument("--positive-end", required=True)
    parser.add_argument("--negative-start", required=True)
    parser.add_argument("--negative-end", required=True)
    parser.add_argument("--threshold-mm", required=True, type=float)
    parser.add_argument("--sample-step-mm", default=0.2, type=float)
    parser.add_argument("--maximum-pad-distance-mm", default=DEFAULT_PAD_LIMIT_MM, type=float,
                        help="Maximum endpoint offset in mm (default: %(default)s)")
    parser.add_argument("--output", help="Write a Markdown and JSON report")
    parser.add_argument("--with-paths", action="store_true",
                        help="Include path geometry and bidirectional samples for the local viewer")


def _parse_args(argv):
    parser = argparse.ArgumentParser(
        prog="lceda-diffpair-audit",
        description="Inspect a routed differential pair without changing the PCB.",
    )
    subparsers = parser.add_subparsers(dest="command")

    file_parser = subparsers.add_parser(
        "file", help="Audit an exported normalized snapshot"
    )
    file_parser.add_argument("--snapshot", required=True)
    _endpoint_arguments(file_parser)

    live_parser = subparsers.add_parser(
        "live", help="Read a PCB through the running JLCEDA Pro CLI"
    )
    live_parser.add_argument("--session", required=True)
    live_parser.add_argument("--project-uuid", required=True)
    live_parser.add_argument("--pcb-uuid", required=True)
    live_parser.add_argument(
        "--locate", nargs="?", const="worst", metavar="P:1|N:1|worst",
        help="Show temporary canvas markers on a new live measurement (default: largest gap)",
    )
    live_parser.add_argument(
        "--snapshot-output",
        help="Save the selected live networks for repeatable offline checks",
    )
    _endpoint_arguments(live_parser)

    scan_parser = subparsers.add_parser(
        "scan", help="Scan EDA-defined pairs or the explicit endpoints in a manifest"
    )
    scan_source = scan_parser.add_mutually_exclusive_group(required=True)
    scan_source.add_argument("--snapshot", help="Normalized offline PCB snapshot")
    scan_source.add_argument("--session", help="Live EDA session ID")
    scan_parser.add_argument("--project-uuid")
    scan_parser.add_argument("--pcb-uuid")
    scan_parser.add_argument("--snapshot-output", help="Save live geometry for repeatable offline checks")
    scan_parser.add_argument("--pairs", help="Explicit endpoint manifest (default: discover EDA-defined pairs)")
    scan_parser.add_argument("--threshold-mm", type=float, default=0.4)
    scan_parser.add_argument("--sample-step-mm", type=float, default=0.2)
    scan_parser.add_argument("--review-length-mm", type=float, default=0.1)
    scan_parser.add_argument("--output", required=True)

    compare_parser = subparsers.add_parser(
        "compare", help="Compare scan results from two snapshots of one PCB"
    )
    compare_parser.add_argument("--before-snapshot", required=True)
    compare_parser.add_argument("--after-snapshot", required=True)
    compare_parser.add_argument("--pairs", help="Explicit endpoint manifest (default: use EDA definitions stored in both snapshots)")
    compare_parser.add_argument("--threshold-mm", type=float, default=0.4)
    compare_parser.add_argument("--sample-step-mm", type=float, default=0.2)
    compare_parser.add_argument("--review-length-mm", type=float, default=0.1)
    compare_parser.add_argument("--output", required=True)
    return parser.parse_args(argv)


def _read_envelope(stdout):
    for line in reversed(stdout.splitlines()):
        candidate = line.strip()
        if not candidate.startswith("{"):
            continue
        try:
            value = json.loads(candidate)
        except ValueError:
            continue
        if isinstance(value, dict) and ("ok" in value or "error" in value):
            return value
    raise ValueError("The EDA CLI did not return a JSON result")


def _invoke_eda(args, payload):
    executable = shutil.which("lceda-pro")
    if executable is None:
        raise RuntimeError(
            "Could not find lceda-pro on PATH. Run the tool from a terminal "
            "that can access the installed mainland client."
        )

    bridge_path = os.path.join(os.path.dirname(__file__), "bridge.js")
    bridge_args = json.dumps({
        "projectUuid": args.project_uuid,
        "boardUuid": args.pcb_uuid,
        **payload,
    }, ensure_ascii=False, separators=(",", ":"))
    command = [
        executable,
        "invoke",
        "--session",
        args.session,
        "--code-file",
        bridge_path,
        "--args",
        bridge_args,
        "--timeout",
        "60000",
    ]
    completed = subprocess.run(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        universal_newlines=True,
        encoding="utf-8",
        errors="replace",
        timeout=70,
    )
    envelope = _read_envelope(completed.stdout)
    if not envelope.get("ok"):
        error = envelope.get("error", {})
        raise RuntimeError(
            "EDA command failed: {} {}".format(
                error.get("code", "unknown"),
                error.get("message", completed.stderr.strip()),
            ).strip()
        )

    snapshot = envelope.get("value")
    if not isinstance(snapshot, dict):
        raise RuntimeError("The EDA bridge returned an invalid response")
    if snapshot.get("projectUuid") != args.project_uuid:
        raise RuntimeError("The EDA bridge returned an unexpected project UUID")
    if snapshot.get("pcbUuid") != args.pcb_uuid:
        raise RuntimeError("The EDA bridge returned an unexpected PCB UUID")
    return snapshot


def _pins(labels):
    pins = []
    for label in labels:
        if "." not in label or not all(label.rsplit(".", 1)):
            raise ValueError(
                "Endpoint {!r} must use the Designator.PadNumber form".format(label)
            )
        designator, pad_number = label.rsplit(".", 1)
        pins.append({"designator": designator, "padNumber": pad_number})
    return pins


def _read_live_snapshot(args):
    labels = [getattr(args, key) for key in
              ("positive_start", "positive_end", "negative_start", "negative_end")]
    return _invoke_eda(args, {"pins": _pins(labels)})


def _location(report, selection):
    directions = {"P": "separationIntervals", "N": "reverseSeparationIntervals"}
    choices = {
        "{}:{}".format(role, index): item
        for role, key in directions.items()
        for index, item in enumerate(report[key], 1)
    }
    if selection == "worst":
        if not choices:
            return None
        selection = max(choices, key=lambda key: choices[key]["maximumDistanceMm"])
    selection = selection.upper()
    if selection not in choices:
        raise ValueError("Unknown interval {}. Use a reported P:1 or N:1 label.".format(selection))
    interval = choices[selection]
    source, opposite = report["positive"], report["negative"]
    if selection.startswith("N:"):
        source, opposite = opposite, source
    return selection, interval, {
        "layerId": interval["layerId"],
        "peak": interval["peakMm"],
        "nearest": interval["nearestMm"],
        "sourceNet": source["net"],
        "oppositeNet": opposite["net"],
    }


def _locate(args, report):
    location = _location(report, args.locate)
    if location is None:
        print("No above-threshold samples to mark.")
        return
    label, item, marker = location
    result = _invoke_eda(args, {"marker": marker})
    if result.get("shown") is not True:
        raise RuntimeError("EDA did not confirm the marker")
    print("EDA marker {} on {} at ({:.4f}, {:.4f}) mm, gap {:.4f} mm".format(
        label, item["layerName"], *item["peakMm"], item["maximumDistanceMm"]
    ))


def _load_snapshot(args):
    if args.command == "live":
        return _read_live_snapshot(args)
    with open(args.snapshot, "r", encoding="utf-8-sig") as source:
        snapshot = json.load(source)
    if not isinstance(snapshot, dict):
        raise ValueError("The snapshot root must be a JSON object")
    return snapshot


def _load_json(path):
    with open(path, "r", encoding="utf-8-sig") as source:
        value = json.load(source)
    if not isinstance(value, dict):
        raise ValueError("{} must contain a JSON object".format(path))
    return value


def _batch_scan(snapshot, pairs, args):
    return scan_snapshot(
        snapshot, pairs, threshold_mm=args.threshold_mm,
        sample_step_mm=args.sample_step_mm,
        review_length_mm=args.review_length_mm,
    )


def _read_live_scan(args, pairs):
    if pairs is None:
        return _invoke_eda(args, {"batch": True, "autoPairs": True})
    labels = sorted({pair[key] for pair in pairs for key in ENDPOINT_KEYS})
    return _invoke_eda(args, {"batch": True, "pins": _pins(labels)})


def _write_report(output_base, report, markdown):
    base, extension = os.path.splitext(output_base)
    if extension.lower() in (".json", ".md", ".markdown"):
        output_base = base

    json_path = output_base + ".json"
    markdown_path = output_base + ".md"
    with open(json_path, "w", encoding="utf-8", newline="\n") as target:
        json.dump(report, target, ensure_ascii=False, indent=2, sort_keys=True)
        target.write("\n")
    with open(markdown_path, "w", encoding="utf-8", newline="\n") as target:
        target.write(markdown)
    return json_path, markdown_path


def _check_output_collisions(output_base, input_paths):
    if not output_base:
        return
    base, extension = os.path.splitext(output_base)
    if extension.lower() in (".json", ".md", ".markdown"):
        output_base = base
    report_paths = {
        os.path.normcase(os.path.abspath(output_base + ".json")),
        os.path.normcase(os.path.abspath(output_base + ".md")),
    }
    for path in input_paths:
        if path and os.path.normcase(os.path.abspath(path)) in report_paths:
            raise ValueError("Report output would overwrite an input file: " + path)


def _check_distinct_inputs(input_paths):
    normalized = [
        os.path.normcase(os.path.abspath(path))
        for path in input_paths if path
    ]
    if len(normalized) != len(set(normalized)):
        raise ValueError("Before and after snapshots must be different files")


def _write_snapshot(path, snapshot):
    with open(path, "w", encoding="utf-8", newline="\n") as target:
        json.dump(snapshot, target, ensure_ascii=False, indent=2, sort_keys=True)
        target.write("\n")


def main(argv=None):
    args = _parse_args(argv)
    if not args.command:
        raise SystemExit("Choose file, live, scan or compare.")

    if args.command == "scan":
        pairs = load_pair_manifest(_load_json(args.pairs)) if args.pairs else None
        _check_output_collisions(args.output, [args.snapshot, args.snapshot_output])
        if args.snapshot:
            if args.snapshot_output or args.project_uuid or args.pcb_uuid:
                raise ValueError("--snapshot-output, --project-uuid and --pcb-uuid require --session")
            snapshot = _load_json(args.snapshot)
        else:
            if not args.project_uuid or not args.pcb_uuid:
                raise ValueError("Live scan requires --project-uuid and --pcb-uuid")
            snapshot = _read_live_scan(args, pairs)
            if args.snapshot_output:
                _write_snapshot(args.snapshot_output, snapshot)
        report = _batch_scan(snapshot, pairs, args)
        markdown = render_scan_markdown(report)
        json_path, markdown_path = _write_report(args.output, report, markdown)
        print("JSON report: {}".format(json_path))
        print("Markdown report: {}".format(markdown_path))
        summary = report["summary"]
        print("Measured {measured}/{total}; {errors} failed, {pending} need endpoints.".format(**summary))
        return 1 if summary["errors"] or summary["pending"] else 0

    if args.command == "compare":
        _check_distinct_inputs([args.before_snapshot, args.after_snapshot])
        _check_output_collisions(
            args.output, [args.before_snapshot, args.after_snapshot]
        )
        pairs = load_pair_manifest(_load_json(args.pairs)) if args.pairs else None
        before = _batch_scan(_load_json(args.before_snapshot), pairs, args)
        after = _batch_scan(_load_json(args.after_snapshot), pairs, args)
        report = compare_scans(before, after)
        markdown = render_comparison_markdown(report)
        json_path, markdown_path = _write_report(args.output, report, markdown)
        print("JSON report: {}".format(json_path))
        print("Markdown report: {}".format(markdown_path))
        print("Compared {} differential pairs; {} changed.".format(
            report["summary"]["total"], report["summary"]["changed"]
        ))
        return 1 if before["summary"]["errors"] or after["summary"]["errors"] else 0

    if args.command == "live" and args.snapshot_output:
        _check_output_collisions(args.output, [args.snapshot_output])
    snapshot = _load_snapshot(args)
    if args.command == "live" and args.snapshot_output:
        _write_snapshot(args.snapshot_output, snapshot)
    report = audit_pair(
        snapshot,
        args.positive_start,
        args.positive_end,
        args.negative_start,
        args.negative_end,
        args.threshold_mm,
        sample_step_mm=args.sample_step_mm,
        maximum_pad_distance_mm=args.maximum_pad_distance_mm,
        include_paths=args.with_paths,
    )
    markdown = render_markdown(report)

    if args.output:
        json_path, markdown_path = _write_report(
            args.output, report, markdown
        )
        print("JSON report: {}".format(json_path))
        print("Markdown report: {}".format(markdown_path))
    else:
        print(markdown)
        print("Use --output to save the JSON data and Markdown report.")
    if args.command == "live" and args.locate:
        _locate(args, report)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired) as exc:
        print("Error: {}".format(exc), file=sys.stderr)
        sys.exit(2)
