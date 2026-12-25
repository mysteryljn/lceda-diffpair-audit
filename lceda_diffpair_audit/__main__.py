"""Command-line entry point for the routing audit."""

import argparse
import json
import os
import shutil
import subprocess
import sys

from .core import DEFAULT_PAD_LIMIT_MM, audit_pair
from .report import render_markdown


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
                        help="Include path geometry and P-to-N samples in JSON for the local viewer")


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
        "--snapshot-output",
        help="Save the selected live networks for repeatable offline checks",
    )
    _endpoint_arguments(live_parser)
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


def _read_live_snapshot(args):
    executable = shutil.which("lceda-pro")
    if executable is None:
        raise RuntimeError(
            "Could not find lceda-pro on PATH. Run the tool from a terminal "
            "that can access the installed mainland client."
        )

    labels = [
        args.positive_start,
        args.positive_end,
        args.negative_start,
        args.negative_end,
    ]
    pins = []
    for label in labels:
        if "." not in label:
            raise ValueError(
                "Endpoint {!r} must use the Designator.PadNumber form".format(label)
            )
        designator, pad_number = label.rsplit(".", 1)
        pins.append({"designator": designator, "padNumber": pad_number})

    bridge_path = os.path.join(os.path.dirname(__file__), "bridge.js")
    bridge_args = json.dumps({
        "projectUuid": args.project_uuid,
        "boardUuid": args.pcb_uuid,
        "pins": pins,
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
            "EDA read failed: {} {}".format(
                error.get("code", "unknown"),
                error.get("message", completed.stderr.strip()),
            ).strip()
        )

    snapshot = envelope.get("value")
    if not isinstance(snapshot, dict):
        raise RuntimeError("The EDA bridge returned an invalid PCB snapshot")
    if snapshot.get("projectUuid") != args.project_uuid:
        raise RuntimeError("The EDA bridge returned an unexpected project UUID")
    if snapshot.get("pcbUuid") != args.pcb_uuid:
        raise RuntimeError("The EDA bridge returned an unexpected PCB UUID")
    return snapshot


def _load_snapshot(args):
    if args.command == "live":
        return _read_live_snapshot(args)
    with open(args.snapshot, "r", encoding="utf-8") as source:
        snapshot = json.load(source)
    if not isinstance(snapshot, dict):
        raise ValueError("The snapshot root must be a JSON object")
    return snapshot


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


def _write_snapshot(path, snapshot):
    with open(path, "w", encoding="utf-8", newline="\n") as target:
        json.dump(snapshot, target, ensure_ascii=False, indent=2, sort_keys=True)
        target.write("\n")


def main(argv=None):
    args = _parse_args(argv)
    if not args.command:
        raise SystemExit("Choose the file or live command.")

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
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired) as exc:
        print("Error: {}".format(exc), file=sys.stderr)
        sys.exit(2)
