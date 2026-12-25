import json
import tempfile
import unittest
from pathlib import Path

from lceda_diffpair_audit.batch import (
    compare_scans,
    discover_pairs,
    load_pair_manifest,
    scan_snapshot,
)
from lceda_diffpair_audit.__main__ import (
    _check_distinct_inputs,
    _check_output_collisions,
)
from lceda_diffpair_audit.report import (
    render_comparison_markdown,
    render_scan_markdown,
)
from test_core import make_snapshot


ROOT = Path(__file__).resolve().parents[1]


class BatchScanTests(unittest.TestCase):
    def test_kvm_manifest_scans_every_archived_pair(self):
        manifest = json.loads(
            (ROOT / "testdata" / "kvm-differential-pairs.json").read_text(
                encoding="utf-8"
            )
        )
        pairs = load_pair_manifest(manifest)
        snapshot = json.loads(
            (ROOT / "testdata" / "kvm-board.json").read_text(encoding="utf-8")
        )
        result = scan_snapshot(snapshot, pairs)

        self.assertEqual(result["summary"]["total"], 15)
        self.assertEqual(result["summary"]["measured"], 15)
        self.assertEqual(result["summary"]["errors"], 0)
        usb = next(item for item in result["pairs"] if item["name"] == "USB_DBG-B")
        self.assertEqual(usb["metrics"]["forwardIntervals"], 7)
        self.assertEqual(usb["metrics"]["reverseIntervals"], 10)
        self.assertEqual(usb["risk"]["grade"], "review")
        self.assertIn("几何优先级不代表", render_scan_markdown(result))

    def test_broken_pair_is_reported_without_stopping_the_scan(self):
        snapshot = make_snapshot(disconnected_positive=True)
        pairs = [{
            "name": "broken",
            "positiveStart": "J1.1", "positiveEnd": "U1.1",
            "negativeStart": "J1.2", "negativeEnd": "U1.2",
        }, {
            "name": "working",
            "positiveStart": "J1.1", "positiveEnd": "U1.1",
            "negativeStart": "J1.2", "negativeEnd": "U1.2",
        }]
        report = scan_snapshot(snapshot, pairs)
        self.assertEqual(report["summary"]["errors"], 2)
        self.assertTrue(all(item["risk"]["grade"] == "unknown" for item in report["pairs"]))
        rendered = render_scan_markdown(report)
        self.assertIn("未测定", rendered)
        self.assertNotIn("高 · 无法完整追踪", rendered)
        self.assertTrue(all("cannot" not in item["risk"]["grade"] for item in report["pairs"]))

    def test_eda_pair_discovery_marks_multi_drop_pads_for_explicit_selection(self):
        snapshot = make_snapshot()
        snapshot["differentialPairs"] = [
            {"name": "single", "positiveNet": "USB_P", "negativeNet": "USB_N"},
            {"name": "branch", "positiveNet": "DBG_DP", "negativeNet": "DBG_DM"},
        ]
        snapshot["endpoints"].extend([
            {"label": "J2.3", "net": "DBG_DP"},
            {"label": "J3.3", "net": "DBG_DP"},
            {"label": "J4.3", "net": "DBG_DP"},
            {"label": "J2.4", "net": "DBG_DM"},
            {"label": "J3.4", "net": "DBG_DM"},
            {"label": "J4.4", "net": "DBG_DM"},
        ])
        pairs, pending = discover_pairs(snapshot)
        self.assertEqual([pair["name"] for pair in pairs], ["single"])
        self.assertEqual([item["name"] for item in pending], ["branch"])
        report = scan_snapshot(snapshot)
        rendered = render_scan_markdown(report)
        self.assertIn("待指定端点", rendered)
        self.assertIn("branch", rendered)

    def test_eda_discovery_snapshot_compares_without_an_endpoint_manifest(self):
        snapshot = make_snapshot()
        snapshot["differentialPairs"] = [
            {"name": "USB", "positiveNet": "USB_P", "negativeNet": "USB_N"}
        ]
        before = scan_snapshot(snapshot)
        after = scan_snapshot(json.loads(json.dumps(snapshot)))
        result = compare_scans(before, after)
        self.assertEqual(result["summary"]["changed"], 0)

    def test_arc_diagnostic_is_unknown_instead_of_a_false_topology_finding(self):
        snapshot = make_snapshot()
        snapshot["unsupportedNets"] = ["USB_P"]
        pair = {
            "name": "curved", "positiveStart": "J1.1", "positiveEnd": "U1.1",
            "negativeStart": "J1.2", "negativeEnd": "U1.2",
        }
        result = scan_snapshot(snapshot, [pair])
        self.assertEqual(result["pairs"][0]["risk"]["grade"], "unknown")
        comparison = compare_scans(result, result)
        self.assertEqual(comparison["pairs"][0]["change"], "unchanged")

    def test_comparison_requires_same_project_identity_and_policy(self):
        pair = {
            "name": "USB", "positiveStart": "J1.1", "positiveEnd": "U1.1",
            "negativeStart": "J1.2", "negativeEnd": "U1.2",
        }
        before = scan_snapshot(make_snapshot(), [pair])
        different = scan_snapshot(make_snapshot(), [pair])
        different["projectUuid"] = "another-project"
        with self.assertRaises(ValueError):
            compare_scans(before, different)
        different = scan_snapshot(make_snapshot(), [pair])
        different["riskPolicy"]["reviewLengthDeltaMm"] = 0.2
        with self.assertRaises(ValueError):
            compare_scans(before, different)

    def test_report_cannot_overwrite_its_source_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            report_base = str(Path(directory) / "scan")
            snapshot_path = str(Path(directory) / "scan.json")
            with self.assertRaises(ValueError):
                _check_output_collisions(report_base, [snapshot_path])
            _check_output_collisions(
                str(Path(directory) / "report"), [snapshot_path]
            )
            with self.assertRaises(ValueError):
                _check_distinct_inputs([snapshot_path, snapshot_path])
    def test_curved_pair_is_flagged_without_stopping_other_pairs(self):
        snapshot = make_snapshot()
        snapshot["unsupportedNets"] = ["USB_P"]
        pair = {
            "name": "curved", "positiveStart": "J1.1", "positiveEnd": "U1.1",
            "negativeStart": "J1.2", "negativeEnd": "U1.2",
        }
        result = scan_snapshot(snapshot, [pair])
        self.assertEqual(result["pairs"][0]["status"], "error")
        self.assertIn("弧形走线", result["pairs"][0]["error"])

    def test_comparison_identifies_geometry_and_priority_change(self):
        before_snapshot = make_snapshot()
        after_snapshot = make_snapshot()
        for endpoint in after_snapshot["endpoints"][2:]:
            endpoint["yMm"] = 0.5
        for segment in after_snapshot["segments"][2:]:
            segment["aMm"][1] = 0.5
            segment["bMm"][1] = 0.5
        after_snapshot["vias"][1]["yMm"] = 0.5
        pair = {
            "name": "USB", "positiveStart": "J1.1", "positiveEnd": "U1.1",
            "negativeStart": "J1.2", "negativeEnd": "U1.2",
        }
        before = scan_snapshot(before_snapshot, [pair])
        after = scan_snapshot(after_snapshot, [pair])

        comparison = compare_scans(before, after)
        entry = comparison["pairs"][0]
        self.assertEqual(entry["change"], "worsened")
        self.assertEqual(entry["riskBefore"], "routine")
        self.assertEqual(entry["riskAfter"], "review")
        self.assertAlmostEqual(entry["maximumGapChangeMm"], 0.3)
        self.assertEqual(
            entry["routeChanged"], {"positive": False, "negative": True}
        )
        self.assertIn("最大间距变化", render_comparison_markdown(comparison))
        self.assertIn("| N |", render_comparison_markdown(comparison))

    def test_comparison_detects_worsening_inside_the_same_grade(self):
        snapshot = make_snapshot()
        shifted = make_snapshot()
        for endpoint in shifted["endpoints"][2:]:
            endpoint["yMm"] = 0.3
        for segment in shifted["segments"][2:]:
            segment["aMm"][1] = 0.3
            segment["bMm"][1] = 0.3
        shifted["vias"][1]["yMm"] = 0.3
        pair = {
            "name": "USB", "positiveStart": "J1.1", "positiveEnd": "U1.1",
            "negativeStart": "J1.2", "negativeEnd": "U1.2",
        }
        before = scan_snapshot(snapshot, [pair])
        after = scan_snapshot(shifted, [pair])
        entry = compare_scans(before, after)["pairs"][0]
        self.assertEqual(entry["riskBefore"], entry["riskAfter"])
        self.assertEqual(entry["change"], "worsened")

    def test_comparison_rejects_different_scan_thresholds(self):
        pair = {
            "name": "USB", "positiveStart": "J1.1", "positiveEnd": "U1.1",
            "negativeStart": "J1.2", "negativeEnd": "U1.2",
        }
        before = scan_snapshot(make_snapshot(), [pair], threshold_mm=0.4)
        after = scan_snapshot(make_snapshot(), [pair], threshold_mm=0.5)
        with self.assertRaises(ValueError):
            compare_scans(before, after)

    def test_manifest_rejects_duplicate_names_and_missing_endpoints(self):
        item = {
            "name": "USB", "positiveStart": "J1.1", "positiveEnd": "U1.1",
            "negativeStart": "J1.2", "negativeEnd": "U1.2",
        }
        self.assertEqual(len(load_pair_manifest({
            "schemaVersion": 1, "pairs": [item]
        })), 1)
        with self.assertRaises(ValueError):
            load_pair_manifest({"schemaVersion": 1, "pairs": [item, item]})
        with self.assertRaises(ValueError):
            load_pair_manifest({"schemaVersion": 1, "pairs": [{"name": "bad"}]})


if __name__ == "__main__":
    unittest.main()
