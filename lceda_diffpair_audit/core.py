"""Geometry checks for a pair of routed PCB networks."""

import heapq
import itertools
import math


DEFAULT_PAD_LIMIT_MM = 0.005


class AuditInputError(ValueError):
    """The snapshot cannot be checked with the selected endpoint labels."""


class RouteNotFoundError(AuditInputError):
    """A selected endpoint cannot reach the other endpoint on its net."""


def _distance(first, second):
    return math.hypot(first[0] - second[0], first[1] - second[1])


def _point_key(point, layer_id):
    return (
        int(layer_id),
        int(round(point[0] * 10000)),
        int(round(point[1] * 10000)),
    )


def _resolve_pad(snapshot, label):
    matches = [
        pad for pad in snapshot.get("endpoints", [])
        if pad.get("label") == label
    ]
    if len(matches) != 1:
        raise AuditInputError(
            "Expected one endpoint named {!r}, found {}".format(
                label, len(matches)
            )
        )
    pad = matches[0]
    if pad.get("resolutionError"):
        raise AuditInputError(pad["resolutionError"])
    if not pad.get("net"):
        raise AuditInputError("Endpoint {!r} has no PCB net".format(label))
    if "xMm" not in pad or "yMm" not in pad or "layerId" not in pad:
        raise AuditInputError("Endpoint {!r} has incomplete geometry".format(label))
    return pad


def _add_edge(graph, start, end, edge):
    graph.setdefault(start, []).append(dict(edge, target=end))
    graph.setdefault(end, []).append(dict(edge, target=start))


def _build_network(snapshot, net):
    graph = {}
    points = {}

    for segment in snapshot.get("segments", []):
        if segment.get("net") != net:
            continue
        if "aMm" not in segment or "bMm" not in segment:
            raise AuditInputError(
                "Segment {!r} is missing its endpoints".format(segment.get("id"))
            )

        start_point = segment["aMm"]
        end_point = segment["bMm"]
        layer_id = segment.get("layerId")
        start = _point_key(start_point, layer_id)
        end = _point_key(end_point, layer_id)
        segment_length = _distance(start_point, end_point)
        if start == end:
            continue
        points[start] = start_point
        points[end] = end_point

        edge = {
            "kind": "track",
            "id": segment.get("id", ""),
            "layerId": int(layer_id),
            "lengthMm": segment_length,
            "startPoint": start_point,
            "endPoint": end_point,
        }
        _add_edge(graph, start, end, edge)

    via_index = 0
    for via in snapshot.get("vias", []):
        if via.get("net") != net:
            continue
        if via.get("viaType") not in (0, "NORMAL", "THROUGH", "THROUGH_HOLE"):
            raise AuditInputError(
                "Via {!r} uses a type that is not supported yet".format(
                    via.get("id")
                )
            )
        via_point = (via.get("xMm"), via.get("yMm"))
        if None in via_point:
            raise AuditInputError(
                "Via {!r} is missing its coordinates".format(via.get("id"))
            )

        # One contact per layer. Connecting nearby bends to the barrel as
        # well as its center would bypass short tracks at zero cost.
        contacts = {}
        for node, point in points.items():
            distance = _distance(point, via_point)
            if distance <= 0.005:
                contacts.setdefault(node[0], []).append((distance, node))

        via_identifier = via.get("id") or "via-{}".format(via_index)
        via_node = ("via", via_identifier, via_index)
        via_index += 1
        for candidates in contacts.values():
            candidates.sort()
            if len(candidates) > 1 and candidates[1][0] - candidates[0][0] < 1e-7:
                raise AuditInputError("Ambiguous via contact: {}".format(via_identifier))
            node = candidates[0][1]
            _add_edge(graph, via_node, node, {
                "kind": "via",
                "id": via_identifier,
                "layerId": None,
                "lengthMm": 0.0,
                "viaType": via.get("viaType"),
            })

    if not graph:
        raise RouteNotFoundError("Net {!r} has no routed segments".format(net))
    return graph, points


def _attach_pad(points, pad, vias, maximum_distance_mm):
    pad_point = (pad["xMm"], pad["yMm"])
    candidates = []

    if int(pad["layerId"]) == 12:
        if pad.get("platedThrough") is not True:
            raise AuditInputError("Unverified multilayer pad: {}".format(pad["label"]))
        contacts = [
            (node, _distance(point, pad_point)) for node, point in points.items()
            if _distance(point, pad_point) <= min(maximum_distance_mm, 0.005)
        ]
        if not contacts:
            raise RouteNotFoundError("No center contact for {}".format(pad["label"]))
        if len(contacts) != 1:
            raise AuditInputError("Multiple contacts for {}".format(pad["label"]))
        node, offset = contacts[0]
        return node, offset, []

    for via_index, via in enumerate(vias):
        via_point = (via.get("xMm"), via.get("yMm"))
        if _distance(via_point, pad_point) > 0.005:
            continue
        for node, point in points.items():
            if _distance(point, via_point) <= 0.005:
                connector_id = None
                if node[0] != int(pad["layerId"]):
                    connector_id = via.get("id") or "via-{}".format(via_index)
                candidates.append((node, point, _distance(point, pad_point),
                                   connector_id))

    if not candidates:
        candidates = [
            (key, point, _distance(point, pad_point), None)
            for key, point in points.items()
            if key[0] == int(pad["layerId"])
        ]
    if not candidates:
        raise RouteNotFoundError(
            "Net {!r} has no routed copper near endpoint layer {}".format(
                pad["net"], pad["layerId"]
            )
        )

    candidates.sort(
        key=lambda item: (
            item[2],
            0 if item[0][0] == int(pad["layerId"]) else 1,
        )
    )
    best = candidates[0]
    if best[2] > maximum_distance_mm:
        raise RouteNotFoundError(
            "Nearest routed copper is {:.3f} mm from endpoint {}".format(
                best[2], pad["label"]
            )
        )
    if (
        len(candidates) > 1
        and abs(candidates[1][2] - best[2]) < 0.00001
        and candidates[1][0][0] == best[0][0]
    ):
        raise AuditInputError(
            "Endpoint {!r} is equally close to more than one routed vertex".format(
                pad["label"]
            )
        )
    return best[0], best[2], [best[3]] if best[3] else []


def _shortest_path(graph, start, end, net):
    distances = {start: 0.0}
    previous = {}
    # Equal costs can reach both integer layer keys and string via keys.
    order = itertools.count()
    queue = [(0.0, next(order), start)]

    while queue:
        distance_so_far, _, node = heapq.heappop(queue)
        if distance_so_far > distances.get(node, math.inf) + 1e-12:
            continue
        if node == end:
            break

        for edge in graph.get(node, []):
            target = edge["target"]
            candidate = distance_so_far + edge["lengthMm"]
            old_distance = distances.get(target, math.inf)
            if candidate < old_distance - 1e-9:
                distances[target] = candidate
                previous[target] = (node, edge)
                heapq.heappush(queue, (candidate, next(order), target))

    if end not in distances:
        raise RouteNotFoundError(
            "No connected route exists on net {!r} between the selected pads".format(
                net
            )
        )

    route = []
    node = end
    while node != start:
        step = previous.get(node)
        if step is None:
            raise AuditInputError("Unable to reconstruct the routed path")
        previous_node, edge = step
        route.append(dict(edge, source=previous_node, target=node))
        node = previous_node
    route.reverse()
    return distances[end], route


def _has_alternative_route(graph, start, end, path):
    for removed_edge in path:
        removed_signature = (removed_edge["kind"], removed_edge["id"])
        visited = {start}
        queue = [start]

        while queue:
            node = queue.pop()
            if node == end:
                return True
            for edge in graph.get(node, []):
                signature = (edge["kind"], edge["id"])
                if signature == removed_signature:
                    continue
                if edge["target"] not in visited:
                    visited.add(edge["target"])
                    queue.append(edge["target"])
    return False


def _trace(snapshot, start_label, end_label, maximum_distance_mm):
    start_pad = _resolve_pad(snapshot, start_label)
    end_pad = _resolve_pad(snapshot, end_label)
    if start_pad["net"] != end_pad["net"]:
        raise AuditInputError(
            "Endpoints {} and {} are on different nets".format(
                start_label, end_label
            )
        )
    if start_label == end_label:
        raise AuditInputError("Start and end must be different pads: " + start_label)
    if start_pad["net"] in snapshot.get("unsupportedNets", []):
        raise AuditInputError("网络 {} 含弧形走线，无法完整测量".format(start_pad["net"]))

    graph, points = _build_network(snapshot, start_pad["net"])
    vias = [via for via in snapshot.get("vias", []) if via.get("net") == start_pad["net"]]
    start, start_offset, start_vias = _attach_pad(
        points, start_pad, vias, maximum_distance_mm
    )
    end, end_offset, end_vias = _attach_pad(
        points, end_pad, vias, maximum_distance_mm
    )
    routed_length, path = _shortest_path(
        graph, start, end, start_pad["net"]
    )
    alternative_route = _has_alternative_route(graph, start, end, path)

    layer_names = {
        int(layer["id"]): layer.get("name", str(layer["id"]))
        for layer in snapshot.get("layers", [])
    }
    length_by_layer = {}
    start_layer = start[0] if int(start_pad["layerId"]) == 12 else int(start_pad["layerId"])
    end_layer = end[0] if int(end_pad["layerId"]) == 12 else int(end_pad["layerId"])
    ordered_layers = [start_layer]
    layer_ids = []
    via_ids = list(start_vias) + list(end_vias)
    traversed_tracks = []
    for edge in path:
        if edge["kind"] == "via":
            via_ids.append(edge["id"])
            continue
        layer_id = edge["layerId"]
        if layer_id not in layer_ids:
            layer_ids.append(layer_id)
        if ordered_layers[-1] != layer_id:
            ordered_layers.append(layer_id)
        length_by_layer[layer_id] = (
            length_by_layer.get(layer_id, 0.0) + edge["lengthMm"]
        )
        traversed_tracks.append(dict(
            edge, startPoint=points[edge["source"]], endPoint=points[edge["target"]]
        ))

    endpoint_offsets = start_offset + end_offset
    total_length = routed_length + endpoint_offsets
    if ordered_layers[-1] != end_layer:
        ordered_layers.append(end_layer)
    if start_layer not in layer_ids:
        layer_ids.insert(0, start_layer)
    if end_layer not in layer_ids:
        layer_ids.append(end_layer)
    length_by_layer[start_layer] = (
        length_by_layer.get(start_layer, 0.0) + start_offset
    )
    length_by_layer[end_layer] = (
        length_by_layer.get(end_layer, 0.0) + end_offset
    )

    return {
        "net": start_pad["net"],
        "start": start_label,
        "end": end_label,
        "startPointMm": [start_pad["xMm"], start_pad["yMm"]],
        "endPointMm": [end_pad["xMm"], end_pad["yMm"]],
        "startPadLeadInMm": start_offset,
        "endPadLeadInMm": end_offset,
        "lengthMm": total_length,
        "layerLengthMm": [
            {
                "id": layer_id,
                "name": layer_names.get(layer_id, str(layer_id)),
                "lengthMm": length_by_layer.get(layer_id, 0.0),
            }
            for layer_id in layer_ids
        ],
        "layerSequence": [
            layer_names.get(layer_id, str(layer_id))
            for layer_id in ordered_layers
        ],
        "viaCount": len(set(via_ids)),
        "alternativeRouteExists": alternative_route,
        "trackEdges": traversed_tracks,
    }


def _closest_point(point, start, end):
    dx = end[0] - start[0]
    dy = end[1] - start[1]
    squared_length = dx * dx + dy * dy
    if squared_length == 0:
        return _distance(point, start), tuple(start)
    projection = (
        (point[0] - start[0]) * dx + (point[1] - start[1]) * dy
    ) / squared_length
    projection = min(1.0, max(0.0, projection))
    nearest = (start[0] + projection * dx, start[1] + projection * dy)
    return _distance(point, nearest), nearest


def _distance_samples(source, opposite, sample_step_mm):
    by_layer = {}
    for edge in opposite["trackEdges"]:
        by_layer.setdefault(edge["layerId"], []).append(edge)

    samples = []
    for edge in source["trackEdges"]:
        layer_id = edge["layerId"]
        candidates = by_layer.get(layer_id, [])
        first, second = edge["startPoint"], edge["endPoint"]
        steps = max(1, int(math.ceil(_distance(first, second) / sample_step_mm)))
        for index in range(steps + 1):
            if (index == 0 and samples and samples[-1]["layerId"] == layer_id
                    and _distance(samples[-1]["point"], first) < 1e-9):
                continue
            fraction = index / float(steps)
            point = (
                first[0] + (second[0] - first[0]) * fraction,
                first[1] + (second[1] - first[1]) * fraction,
            )
            nearest = min((
                _closest_point(point, item["startPoint"], item["endPoint"])
                for item in candidates
            ), key=lambda match: match[0], default=(None, None))
            samples.append({
                "layerId": layer_id,
                "point": point,
                "distanceMm": nearest[0],
                "nearestMm": nearest[1],
            })
    return samples


def _separation_intervals(samples, threshold_mm):
    intervals = []
    active = None
    for sample in samples:
        separated = sample["distanceMm"] is not None and sample["distanceMm"] > threshold_mm
        if not separated:
            if active is not None:
                intervals.append(active)
                active = None
            continue

        if active is None or active["layerId"] != sample["layerId"]:
            if active is not None:
                intervals.append(active)
            active = {
                "layerId": sample["layerId"],
                "startMm": sample["point"],
                "endMm": sample["point"],
                "maximumDistanceMm": sample["distanceMm"],
                "peakMm": sample["point"],
                "nearestMm": sample["nearestMm"],
                "sampleCount": 1,
            }
        else:
            active["endMm"] = sample["point"]
            if sample["distanceMm"] > active["maximumDistanceMm"]:
                active["maximumDistanceMm"] = sample["distanceMm"]
                active["peakMm"] = sample["point"]
                active["nearestMm"] = sample["nearestMm"]
            active["sampleCount"] += 1

    if active is not None:
        intervals.append(active)
    return intervals


def audit_pair(snapshot, positive_start, positive_end, negative_start,
               negative_end, threshold_mm, sample_step_mm=0.2,
               maximum_pad_distance_mm=DEFAULT_PAD_LIMIT_MM, include_paths=False):
    if not math.isfinite(threshold_mm) or threshold_mm < 0:
        raise AuditInputError("The separation threshold must be finite and non-negative")
    if not math.isfinite(sample_step_mm) or sample_step_mm <= 0:
        raise AuditInputError("The sampling step must be finite and positive")
    if not math.isfinite(maximum_pad_distance_mm) or maximum_pad_distance_mm <= 0:
        raise AuditInputError("The pad attachment limit must be finite and positive")

    positive = _trace(
        snapshot, positive_start, positive_end, maximum_pad_distance_mm
    )
    negative = _trace(
        snapshot, negative_start, negative_end, maximum_pad_distance_mm
    )
    if positive["net"] == negative["net"]:
        raise AuditInputError("Positive and negative endpoints use the same net")

    samples = _distance_samples(positive, negative, sample_step_mm)
    intervals = _separation_intervals(samples, threshold_mm)
    reverse_samples = _distance_samples(negative, positive, sample_step_mm)
    reverse_intervals = _separation_intervals(reverse_samples, threshold_mm)
    layer_names = {
        int(layer["id"]): layer.get("name", str(layer["id"]))
        for layer in snapshot.get("layers", [])
    }
    for interval in itertools.chain(intervals, reverse_intervals):
        interval["layerName"] = layer_names.get(
            interval["layerId"], str(interval["layerId"])
        )
    for route, other in ((positive, negative), (negative, positive)):
        other_layers = {item["layerId"] for item in other["trackEdges"]}
        route["unpairedLayers"] = [
            item["name"] for item in route["layerLengthMm"]
            if item["lengthMm"] > 0 and item["id"] not in other_layers
        ]
    for route in (positive, negative):
        tracks = route.pop("trackEdges")
        if include_paths:
            route["tracks"] = [
                [item["layerId"], *item["startPoint"], *item["endPoint"]]
                for item in tracks
            ]
    report = {
        "projectUuid": snapshot.get("projectUuid", ""),
        "pcbUuid": snapshot.get("pcbUuid", ""),
        "thresholdMm": threshold_mm,
        "sampleStepMm": sample_step_mm,
        "lengthDeltaMm": abs(positive["lengthMm"] - negative["lengthMm"]),
        "positive": positive,
        "negative": negative,
        "separationIntervals": intervals,
        "reverseSeparationIntervals": reverse_intervals,
        "notes": [
            "Lengths are routed centerline distances in the board plane.",
            "The geometry threshold is a review aid, not an impedance or eye-diagram result.",
            "Pad-internal copper and via-barrel propagation delay are outside this measurement.",
        ],
    }
    if include_paths:
        for key, points in (("samples", samples), ("reverseSamples", reverse_samples)):
            report[key] = [
                [sample["layerId"], *sample["point"], sample["distanceMm"]]
                for sample in points
            ]
    return report
