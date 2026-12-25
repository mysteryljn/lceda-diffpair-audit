"""Manifest-based multi-pair scans and snapshot comparisons."""

import hashlib
import json
import math

from .core import AuditInputError, audit_pair


ENDPOINT_KEYS = ("positiveStart", "positiveEnd", "negativeStart", "negativeEnd")
GRADE_ORDER = {"routine": 0, "review": 1, "high": 2}


def load_pair_manifest(data):
    if not isinstance(data, dict) or data.get("schemaVersion") != 1:
        raise ValueError("Pair manifest must be a schemaVersion 1 JSON object")
    pairs = data.get("pairs")
    if not isinstance(pairs, list) or not pairs:
        raise ValueError("Pair manifest must contain a non-empty pairs list")

    names = set()
    required = ("name",) + ENDPOINT_KEYS
    normalized = []
    for index, item in enumerate(pairs, 1):
        if not isinstance(item, dict) or any(
            not isinstance(item.get(key), str) or not item[key].strip()
            for key in required
        ):
            raise ValueError("Pair {} is missing a name or endpoint label".format(index))
        pair = {key: item[key].strip() for key in required}
        if pair["name"] in names:
            raise ValueError("Duplicate pair name {!r}".format(pair["name"]))
        names.add(pair["name"])
        normalized.append(pair)
    return normalized


def discover_pairs(snapshot):
    """Use the board's own P/N assignments. Multi-drop nets require explicit pads."""
    definitions = snapshot.get("differentialPairs")
    if not isinstance(definitions, list) or not definitions:
        raise ValueError("No EDA differential pair definitions in this snapshot. Supply --pairs.")
    for definition in definitions:
        if (not isinstance(definition, dict)
                or any(not isinstance(definition.get(key), str) or not definition[key]
                       for key in ("name", "positiveNet", "negativeNet"))):
            raise ValueError("Malformed EDA differential pair definition")
    pads_by_net = {}
    for pad in snapshot["endpoints"]:
        pads_by_net.setdefault(pad.get("net"), []).append(pad["label"])
    pairs, pending = [], []
    names = set()
    for definition in sorted(definitions, key=lambda item: item["name"]):
        name = definition["name"]
        if name in names:
            raise ValueError("Duplicate EDA differential pair name: " + name)
        names.add(name)
        positive, negative = (sorted(pads_by_net.get(definition[key], []))
                              for key in ("positiveNet", "negativeNet"))
        owners_p = [label.rpartition(".")[0] for label in positive]
        owners_n = [label.rpartition(".")[0] for label in negative]
        by_n = dict(zip(owners_n, negative))
        if (len(positive) == len(negative) == 2 and len(set(owners_p)) == 2
                and set(owners_p) == set(owners_n) and all(owners_p)):
            pairs.append({"name": name, "positiveStart": positive[0], "positiveEnd": positive[1],
                          "negativeStart": by_n[owners_p[0]], "negativeEnd": by_n[owners_p[1]]})
        else:
            pending.append({"name": name, "positivePads": positive, "negativePads": negative})
    return pairs, pending


def _grade(report, review_length_mm):
    p, n = report["positive"], report["negative"]
    threshold = report["thresholdMm"]
    gap = max((s[3] for group in ("samples", "reverseSamples") for s in report[group]
               if s[3] is not None), default=None)
    length_delta = report["lengthDeltaMm"]
    via_delta = abs(p["viaCount"] - n["viaCount"])
    ambiguous = p["alternativeRouteExists"] or n["alternativeRouteExists"]
    unpaired = {"P": p["unpairedLayers"], "N": n["unpairedLayers"]}
    findings = []
    if ambiguous:
        findings.append("存在多条可达铜路，当前长度采用最短路径")
    if via_delta:
        findings.append("P/N 过孔数相差 {}".format(via_delta))
    if gap is not None and gap > threshold:
        findings.append("最大同层中心线间距 {:.3f} mm，超过 {:.3f} mm 阈值".format(gap, threshold))
    if length_delta >= review_length_mm:
        findings.append("P/N 平面长度差 {:.4f} mm".format(length_delta))
    if gap is None:
        findings.append("没有可比较的同层采样点")
    for role, layers in unpaired.items():
        if layers:
            findings.append("{} 线在 {} 缺少同层对侧走线".format(role, "、".join(layers)))
    grade = "high" if ambiguous or via_delta else ("review" if findings else "routine")
    peaks = ((role + ":" + str(index), interval) for role, key in
             (("P", "separationIntervals"), ("N", "reverseSeparationIntervals"))
             for index, interval in enumerate(report[key], 1))
    label, peak = max(peaks, key=lambda entry: entry[1]["maximumDistanceMm"], default=(None, None))
    location = ({"interval": label, "layer": peak["layerName"], "pointMm": peak["peakMm"]}
                if peak else None)
    return {"grade": grade, "maximumGapMm": gap, "peak": location, "lengthDeltaMm": length_delta,
            "viaCountDelta": via_delta, "unpairedLayers": unpaired, "findings": findings}


def _route_signature(route):
    # Follow the measured pad-to-pad path, independent of CAD primitive IDs.
    def coordinates(point):
        return [round(v * 1e9) for v in point]
    geometry = [route["net"], coordinates(route["startPointMm"]), coordinates(route["endPointMm"]),
                [[t[0], *coordinates(t[1:])] for t in route["tracks"]]]
    return hashlib.sha256(json.dumps(geometry, separators=(",", ":")).encode("utf-8")).hexdigest()


def scan_snapshot(snapshot, pairs=None, threshold_mm=0.4, sample_step_mm=0.2,
                  review_length_mm=0.1):
    if not isinstance(snapshot, dict) or not isinstance(snapshot.get("endpoints"), list):
        raise ValueError("Snapshot must be an object with an endpoint list")
    if any(not math.isfinite(v) for v in (threshold_mm, sample_step_mm, review_length_mm)):
        raise ValueError("Scan thresholds must be finite")
    if threshold_mm < 0 or sample_step_mm <= 0 or review_length_mm < 0:
        raise ValueError("Thresholds must be non-negative and sample step positive")
    mode = "eda" if pairs is None else "manifest"
    pending = []
    if pairs is None:
        pairs, pending = discover_pairs(snapshot)
    results = []
    for pair in pairs:
        endpoints = {k: pair[k] for k in ENDPOINT_KEYS}
        item = {"name": pair["name"], "endpoints": endpoints}
        try:
            report = audit_pair(snapshot, *(endpoints[k] for k in ENDPOINT_KEYS),
                                threshold_mm=threshold_mm, sample_step_mm=sample_step_mm,
                                include_paths=True)
        except AuditInputError as error:
            item.update({"status": "error", "error": str(error),
                         "risk": {"grade": "unknown", "findings": [str(error)]}})
        else:
            positive, negative = report["positive"], report["negative"]
            item.update({
                "status": "measured",
                "risk": _grade(report, review_length_mm),
                "metrics": {
                    "positiveLengthMm": positive["lengthMm"],
                    "negativeLengthMm": negative["lengthMm"],
                    "lengthDeltaMm": report["lengthDeltaMm"],
                    "positiveViaCount": positive["viaCount"],
                    "negativeViaCount": negative["viaCount"],
                    "positiveLayerSequence": positive["layerSequence"],
                    "negativeLayerSequence": negative["layerSequence"],
                    "positiveRouteSignature": _route_signature(positive),
                    "negativeRouteSignature": _route_signature(negative),
                    "forwardIntervals": len(report["separationIntervals"]),
                    "reverseIntervals": len(report["reverseSeparationIntervals"]),
                    "alternativeRoute": (positive["alternativeRouteExists"]
                                         or negative["alternativeRouteExists"]),
                },
            })
        results.append(item)

    counts = {grade: sum(item["risk"]["grade"] == grade for item in results)
              for grade in ("high", "review", "routine", "unknown")}
    errors = sum(item["status"] == "error" for item in results)
    return {
        "schemaVersion": 1, "source": mode, "pending": pending,
        "projectUuid": snapshot.get("projectUuid", ""), "pcbUuid": snapshot.get("pcbUuid", ""),
        "thresholdMm": threshold_mm, "sampleStepMm": sample_step_mm,
        "riskPolicy": {"reviewLengthDeltaMm": review_length_mm, "reviewGapAboveMm": threshold_mm},
        "summary": {"total": len(results) + len(pending), "measured": len(results) - errors,
                    "errors": errors, "pending": len(pending), "grades": counts},
        "pairs": results,
    }


def _classify_change(first, second):
    if first == second:
        return "unchanged"
    old_grade, new_grade = first["risk"]["grade"], second["risk"]["grade"]
    if "unknown" in (old_grade, new_grade):
        return "changed" if first != second else "unchanged"
    if first["endpoints"] != second["endpoints"]:
        return "changed"
    if old_grade != new_grade:
        return "improved" if GRADE_ORDER[new_grade] < GRADE_ORDER[old_grade] else "worsened"
    if first["status"] != "measured" or second["status"] != "measured":
        return "changed"
    def indicators(item):
        risk = item["risk"]
        return (risk["maximumGapMm"], risk["lengthDeltaMm"], risk["viaCountDelta"],
                sum(len(v) for v in risk["unpairedLayers"].values()),
                int(item["metrics"]["alternativeRoute"]))
    signs = set()
    for old, new in zip(indicators(first), indicators(second)):
        if old is None or new is None:
            if old != new:
                return "changed"
        elif abs(new - old) > 1e-9:
            signs.add(1 if new > old else -1)
    if signs == {1}:
        return "worsened"
    if signs == {-1}:
        return "improved"
    return "changed"


def compare_scans(before, after):
    for key in ("projectUuid", "pcbUuid"):
        if not before.get(key) or before[key] != after.get(key):
            raise ValueError("Before and after must identify the same project and PCB")
    for key in ("source", "thresholdMm", "sampleStepMm", "riskPolicy"):
        if before[key] != after[key]:
            raise ValueError("Inconsistent scan settings: " + key)
    if before["pending"] or after["pending"]:
        raise ValueError("Resolve pending endpoints with --pairs before comparing")
    old = {item["name"]: item for item in before["pairs"]}
    new = {item["name"]: item for item in after["pairs"]}
    changes = []
    for name in sorted(set(old) | set(new)):
        first, second = old.get(name), new.get(name)
        if first is None:
            change = "added"
        elif second is None:
            change = "removed"
        else:
            change = _classify_change(first, second)
        length_delta = gap_delta = None
        route_changes = None
        if (first and second and first["endpoints"] == second["endpoints"]
                and first["status"] == second["status"] == "measured"):
            length_delta = round(second["risk"]["lengthDeltaMm"] - first["risk"]["lengthDeltaMm"], 9)
            old_gap, new_gap = first["risk"]["maximumGapMm"], second["risk"]["maximumGapMm"]
            if old_gap is not None and new_gap is not None:
                gap_delta = round(new_gap - old_gap, 9)
            route_changes = {
                role: first["metrics"][role + "RouteSignature"]
                      != second["metrics"][role + "RouteSignature"]
                for role in ("positive", "negative")
            }
        changes.append({"name": name, "change": change,
                        "riskBefore": first["risk"]["grade"] if first else None,
                        "riskAfter": second["risk"]["grade"] if second else None,
                        "lengthDeltaChangeMm": length_delta, "maximumGapChangeMm": gap_delta,
                        "routeChanged": route_changes,
                        "before": first, "after": second})

    return {
        "schemaVersion": 1, "projectUuid": before["projectUuid"], "pcbUuid": before["pcbUuid"],
        "thresholdMm": before["thresholdMm"], "sampleStepMm": before["sampleStepMm"],
        "riskPolicy": before["riskPolicy"],
        "summary": {"total": len(changes),
                    "changed": sum(i["change"] != "unchanged" for i in changes),
                    "improved": sum(i["change"] == "improved" for i in changes),
                    "worsened": sum(i["change"] == "worsened" for i in changes)},
        "pairs": changes,
    }
