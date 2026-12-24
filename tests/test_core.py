import unittest

from lceda_diffpair_audit.core import (
    AuditInputError,
    RouteNotFoundError,
    audit_pair,
)


def make_snapshot(disconnected_positive=False, duplicate_positive=False):
    positive_segments = [
        {
            "id": "P-top",
            "net": "USB_P",
            "layerId": 1,
            "aMm": [0.0, 0.0],
            "bMm": [2.0, 0.0],
        }
    ]
    if duplicate_positive:
        positive_segments.append({
            "id": "P-top-duplicate",
            "net": "USB_P",
            "layerId": 1,
            "aMm": [0.0, 0.0],
            "bMm": [2.0, 0.0],
        })
    if not disconnected_positive:
        positive_segments.append({
            "id": "P-bottom",
            "net": "USB_P",
            "layerId": 2,
            "aMm": [2.0, 0.0],
            "bMm": [4.0, 0.0],
        })

    return {
        "projectUuid": "fixture-project",
        "pcbUuid": "fixture-board",
        "layers": [
            {"id": 1, "name": "Top Layer", "type": "SIGNAL"},
            {"id": 2, "name": "Bottom Layer", "type": "SIGNAL"},
        ],
        "endpoints": [
            {
                "label": "J1.1",
                "net": "USB_P",
                "layerId": 1,
                "xMm": 0.0,
                "yMm": 0.0,
            },
            {
                "label": "U1.1",
                "net": "USB_P",
                "layerId": 2,
                "xMm": 4.0,
                "yMm": 0.0,
            },
            {
                "label": "J1.2",
                "net": "USB_N",
                "layerId": 1,
                "xMm": 0.0,
                "yMm": 0.2,
            },
            {
                "label": "U1.2",
                "net": "USB_N",
                "layerId": 2,
                "xMm": 4.0,
                "yMm": 0.2,
            },
        ],
        "segments": positive_segments + [
            {
                "id": "N-top",
                "net": "USB_N",
                "layerId": 1,
                "aMm": [0.0, 0.2],
                "bMm": [2.0, 0.2],
            },
            {
                "id": "N-bottom",
                "net": "USB_N",
                "layerId": 2,
                "aMm": [2.0, 0.2],
                "bMm": [4.0, 0.2],
            },
        ],
        "vias": [
            {
                "id": "P-via",
                "net": "USB_P",
                "xMm": 2.0,
                "yMm": 0.0,
                "viaType": 0,
            },
            {
                "id": "N-via",
                "net": "USB_N",
                "xMm": 2.0,
                "yMm": 0.2,
                "viaType": 0,
            },
        ],
    }


class DifferentialAuditTests(unittest.TestCase):
    def audit(self, snapshot, threshold):
        return audit_pair(
            snapshot,
            "J1.1",
            "U1.1",
            "J1.2",
            "U1.2",
            threshold,
            sample_step_mm=0.2,
        )

    def test_two_layer_paths_report_length_layers_and_vias(self):
        report = self.audit(make_snapshot(), threshold=0.25)

        self.assertAlmostEqual(report["positive"]["lengthMm"], 4.0)
        self.assertAlmostEqual(report["negative"]["lengthMm"], 4.0)
        self.assertEqual(report["positive"]["viaCount"], 1)
        self.assertEqual(
            report["positive"]["layerSequence"],
            ["Top Layer", "Bottom Layer"],
        )

    def test_threshold_change_reports_and_clears_separation(self):
        separated = self.audit(make_snapshot(), threshold=0.15)
        clear = self.audit(make_snapshot(), threshold=0.25)

        self.assertTrue(separated["separationIntervals"])
        self.assertFalse(clear["separationIntervals"])

    def test_broken_trace_is_reported_as_disconnected(self):
        with self.assertRaises(RouteNotFoundError):
            self.audit(make_snapshot(disconnected_positive=True), threshold=0.25)

    def test_multiple_equal_routes_are_flagged(self):
        report = self.audit(
            make_snapshot(duplicate_positive=True),
            threshold=0.25,
        )

        self.assertTrue(report["positive"]["alternativeRouteExists"])

    def test_longer_copper_bypass_is_also_flagged(self):
        snapshot = make_snapshot()
        snapshot["segments"].extend([
            {
                "id": "P-bypass-a",
                "net": "USB_P",
                "layerId": 1,
                "aMm": [0.0, 0.0],
                "bMm": [1.0, 1.0],
            },
            {
                "id": "P-bypass-b",
                "net": "USB_P",
                "layerId": 1,
                "aMm": [1.0, 1.0],
                "bMm": [2.0, 0.0],
            },
        ])
        report = self.audit(snapshot, threshold=0.25)

        self.assertTrue(report["positive"]["alternativeRouteExists"])

    def test_same_net_cannot_be_a_differential_pair(self):
        with self.assertRaises(AuditInputError):
            audit_pair(
                make_snapshot(),
                "J1.1",
                "U1.1",
                "J1.1",
                "U1.1",
                0.25,
            )


if __name__ == "__main__":
    unittest.main()
