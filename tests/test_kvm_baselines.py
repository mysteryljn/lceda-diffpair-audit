import json
import os
import unittest

from lceda_diffpair_audit.core import audit_pair
from lceda_diffpair_audit.verify_kvm import verify


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTDATA = os.path.join(ROOT, "testdata")


def load_snapshot(name):
    path = os.path.join(TESTDATA, name)
    with open(path, "r", encoding="utf-8") as source:
        return json.load(source)


class KvmBaselineTests(unittest.TestCase):
    def audit(self, case, positive_start, negative_start, threshold=0.4):
        snapshot = load_snapshot(
            "kvm-usb-debug-{}-snapshot.json".format(case)
        )
        return audit_pair(
            snapshot,
            positive_start,
            "U5.5",
            negative_start,
            "U5.6",
            threshold,
            sample_step_mm=0.2,
        )

    def test_all_endpoint_measurements_match_the_archived_csv(self):
        results, worst = verify(load_snapshot("kvm-board.json"))
        self.assertEqual(len(results), 15)
        self.assertLess(worst, 0.000005)
        self.assertAlmostEqual(results["USB_DBG-B"]["lengthDeltaMm"], 0.04345, places=5)
        self.assertEqual(results["ETH_TX"]["positive"]["layerSequence"], ["Inner2", "Top Layer"])

    def test_usb_debug_a_matches_endpoint_measurement(self):
        report = self.audit("a", "J6.A6", "J6.A7")

        self.assertAlmostEqual(report["positive"]["lengthMm"], 15.64171, places=5)
        self.assertAlmostEqual(report["negative"]["lengthMm"], 15.64218, places=5)
        self.assertEqual(report["positive"]["viaCount"], 4)
        self.assertEqual(report["negative"]["viaCount"], 4)
        self.assertEqual(
            report["positive"]["layerSequence"],
            [
                "Top Layer",
                "Inner3",
                "Top Layer",
                "Inner2",
                "Top Layer",
            ],
        )

    def test_usb_debug_b_matches_endpoint_measurement(self):
        report = self.audit("b", "J6.B6", "J6.B7")

        self.assertAlmostEqual(report["positive"]["lengthMm"], 17.07652, places=5)
        self.assertAlmostEqual(report["negative"]["lengthMm"], 17.03307, places=5)
        self.assertEqual(report["positive"]["viaCount"], 5)
        self.assertEqual(report["negative"]["viaCount"], 5)
        self.assertTrue(report["separationIntervals"])

    def test_kvm_screening_responds_to_the_selected_threshold(self):
        screened = self.audit("a", "J6.A6", "J6.A7", threshold=0.4)
        relaxed = self.audit("a", "J6.A6", "J6.A7", threshold=2.0)

        self.assertTrue(screened["separationIntervals"])
        self.assertFalse(relaxed["separationIntervals"])


if __name__ == "__main__":
    unittest.main()
