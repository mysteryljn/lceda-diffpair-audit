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

    def test_endpad_gap_is_not_silently_bridged(self):
        snapshot = make_snapshot()
        snapshot["segments"][1]["bMm"] = [3.8, 0]
        with self.assertRaises(RouteNotFoundError):
            self.audit(snapshot, 0.25)

    def test_reversed_segment_keeps_route_direction_and_peak(self):
        snapshot = make_snapshot()
        segment = snapshot["segments"][0]
        segment["aMm"], segment["bMm"] = segment["bMm"], segment["aMm"]
        interval = self.audit(snapshot, 0.15)["separationIntervals"][0]
        self.assertEqual(interval["startMm"], (0, 0))
        self.assertEqual(interval["endMm"], (2, 0))
        self.assertEqual(interval["peakMm"], (0, 0))

    def test_short_bend_next_to_via_is_included(self):
        snapshot = make_snapshot()
        bend = [2, 0.004]
        snapshot["segments"][0]["bMm"] = bend
        snapshot["segments"].append({
            "id": "bend", "net": "USB_P", "layerId": 1,
            "aMm": bend, "bMm": [2, 0],
        })
        path = self.audit(snapshot, 0.25)["positive"]
        self.assertAlmostEqual(path["lengthMm"], (4 + 0.004 ** 2) ** 0.5 + 0.004 + 2)
        self.assertFalse(path["alternativeRouteExists"])

    def test_multilayer_contact_requires_plating_and_unique_layer(self):
        snapshot = make_snapshot()
        pad = snapshot["endpoints"][0]
        pad["layerId"] = 12
        with self.assertRaises(AuditInputError):
            self.audit(snapshot, 0.25)
        pad["platedThrough"] = True
        path = self.audit(snapshot, 0.25)["positive"]
        self.assertEqual(path["layerSequence"], ["Top Layer", "Bottom Layer"])
        self.assertEqual(path["viaCount"], 1)
        snapshot["segments"].append({
            "id": "second", "net": "USB_P", "layerId": 2,
            "aMm": [0, 0], "bMm": [1, 0],
        })
        with self.assertRaises(AuditInputError):
            self.audit(snapshot, 0.25)

    def test_unpaired_layer_is_reported(self):
        snapshot = make_snapshot()
        snapshot["segments"][2]["layerId"] = 3
        snapshot["endpoints"][2]["layerId"] = 3
        report = self.audit(snapshot, 0.25)
        self.assertEqual(report["positive"]["unpairedLayers"], ["Top Layer"])
        self.assertEqual(report["negative"]["unpairedLayers"], ["3"])

    def test_negative_detour_is_visible_only_in_reverse(self):
        snapshot = make_snapshot()
        vertices = [[0, 0.2], [0.9, 0.2], [1, 1], [1.1, 0.2], [2, 0.2]]
        snapshot["segments"][2:3] = [
            dict(snapshot["segments"][2], id="N-{}".format(i), aMm=a, bMm=b)
            for i, (a, b) in enumerate(zip(vertices, vertices[1:]))
        ]
        report = self.audit(snapshot, 0.25)
        self.assertEqual(report["separationIntervals"], [])
        reverse, = report["reverseSeparationIntervals"]
        self.assertEqual(reverse["peakMm"], (1, 1))
        self.assertEqual(reverse["nearestMm"], (1, 0))
        self.assertAlmostEqual(reverse["maximumDistanceMm"], 1.0)

    def test_swapping_legs_swaps_intervals_and_samples(self):
        snapshot = make_snapshot()
        labels = ["J1.1", "U1.1", "J1.2", "U1.2"]
        swapped = labels[2:] + labels[:2]
        a = audit_pair(snapshot, *labels, threshold_mm=0.15, include_paths=True)
        b = audit_pair(snapshot, *swapped, threshold_mm=0.15, include_paths=True)
        self.assertEqual(a["samples"], b["reverseSamples"])
        self.assertEqual(a["reverseSeparationIntervals"], b["separationIntervals"])
        self.assertTrue(all(len(row) == 4 for row in a["samples"]))

    def test_equal_threshold_excludes_both_directions(self):
        report = self.audit(make_snapshot(), 0.2)
        self.assertEqual(report["separationIntervals"], [])
        self.assertEqual(report["reverseSeparationIntervals"], [])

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
