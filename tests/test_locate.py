import json
import unittest
from pathlib import Path
from unittest.mock import patch

from lceda_diffpair_audit.__main__ import _locate, _location, _parse_args
from lceda_diffpair_audit.core import audit_pair


class LocateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(__file__).resolve().parents[1] / "testdata" / "kvm-usb-debug-b-snapshot.json"
        snapshot = json.loads(path.read_text(encoding="utf-8"))
        cls.report = audit_pair(snapshot, "J6.B6", "U5.5", "J6.B7", "U5.6", 0.4)
        cls.args = _parse_args([
            "live", "--session", "test", "--project-uuid", snapshot["projectUuid"],
            "--pcb-uuid", snapshot["pcbUuid"], "--positive-start", "J6.B6",
            "--positive-end", "U5.5", "--negative-start", "J6.B7",
            "--negative-end", "U5.6", "--threshold-mm", "0.4", "--locate",
        ])

    def test_direction_and_coordinates(self):
        self.assertEqual(len(self.report["separationIntervals"]), 7)
        self.assertEqual(len(self.report["reverseSeparationIntervals"]), 10)
        label, interval, marker = _location(self.report, self.args.locate)
        self.assertEqual(label, "N:9")
        self.assertEqual(_location(self.report, "N:9"), (label, interval, marker))
        self.assertEqual(marker["nearest"], interval["nearestMm"])
        self.assertAlmostEqual(interval["maximumDistanceMm"], 2.39161, places=5)
        self.assertEqual(marker["sourceNet"], "DBG_DM")
        self.assertEqual(marker["oppositeNet"], "DBG_DP")
        _, first, marker = _location(self.report, "P:1")
        self.assertEqual(marker["layerId"], 16)
        self.assertEqual(first["peakMm"], marker["peak"])
        self.assertEqual(marker["sourceNet"], "DBG_DP")

    def test_unknown_or_empty_selection(self):
        for name in ("P:0", "N:11", "X:1"):
            with self.assertRaises(ValueError):
                _location(self.report, name)
        empty = dict(self.report, separationIntervals=[], reverseSeparationIntervals=[])
        self.assertIsNone(_location(empty, "worst"))

    @patch("lceda_diffpair_audit.__main__._invoke_eda")
    def test_marker_must_be_confirmed_by_eda(self, invoke):
        invoke.return_value = {"shown": False}
        with self.assertRaises(RuntimeError):
            _locate(self.args, self.report)
        self.assertIn("marker", invoke.call_args[0][1])
