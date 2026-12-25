"""Human-readable Markdown report rendering."""


def _escape(value):
    return str(value).replace("|", "\\|").replace("\n", " ")


def _route_lines(route):
    rows = []
    for item in route["layerLengthMm"]:
        rows.append(
            "| {} | {:.4f} |".format(
                _escape(item["name"]), item["lengthMm"]
            )
        )
    return "\n".join(rows)


def _point(coords):
    if coords is None:
        return "—"
    return "({:.3f}, {:.3f})".format(*coords)


def render_markdown(report):
    positive = report["positive"]
    negative = report["negative"]
    lines = [
        "# 差分布线复核",
        "",
        "| 腿 | 网络 | 端点 | 平面长度 | 过孔数 | 层序 |",
        "|---|---|---|---:|---:|---|",
    ]
    for role, route in (("P", positive), ("N", negative)):
        lines.append(
            "| {} | {} | {} → {} | {:.4f} mm | {} | {} |".format(
                role,
                _escape(route["net"]),
                _escape(route["start"]),
                _escape(route["end"]),
                route["lengthMm"],
                route["viaCount"],
                _escape(" → ".join(route["layerSequence"])),
            )
        )

    lines.extend([
        "",
        "P/N 平面长度差为 {:.5f} mm。".format(report["lengthDeltaMm"]),
        "",
        "## 分层长度",
        "",
        "| P 层 | 长度 (mm) |",
        "|---|---:|",
        _route_lines(positive),
        "",
        "| N 层 | 长度 (mm) |",
        "|---|---:|",
        _route_lines(negative),
        "",
        "## 局部几何筛查",
        "",
        "按采样方向计算到对侧同层中心线的最近距离。阈值为 {:.3f} mm，最大采样步长为 {:.3f} mm。".format(
            report["thresholdMm"], report["sampleStepMm"]
        ),
    ])

    directions = (("P → N", "separationIntervals"), ("N → P", "reverseSeparationIntervals"))
    for direction, key in directions:
        if key not in report:
            continue
        lines.extend(["", "### " + direction, ""])
        if not report[key]:
            lines.append("可比较区段中未检测到超阈值的采样点。")
            continue
        lines.extend([
            "| 编号 | 图层 | 起点 (mm) | 终点 (mm) | 峰值坐标 → 对侧最近点 (mm) | 最大间距 (mm) | 采样点 |",
            "|---|---|---|---|---|---:|---:|",
        ])
        for index, interval in enumerate(report[key], 1):
            lines.append("| {}:{} | {} | {} | {} | {} → {} | {:.3f} | {} |".format(
                direction[0], index, _escape(interval["layerName"]),
                _point(interval["startMm"]), _point(interval["endMm"]),
                _point(interval.get("peakMm")), _point(interval.get("nearestMm")),
                interval["maximumDistanceMm"], interval["sampleCount"],
            ))

    for role, route in (("P", positive), ("N", negative)):
        if route["unpairedLayers"]:
            lines.append("")
            lines.append("**{} 线以下图层缺少同层对侧走线，需另查**  {}".format(
                role, _escape("、".join(route["unpairedLayers"]))
            ))

    if positive["alternativeRouteExists"] or negative["alternativeRouteExists"]:
        lines.extend([
            "",
            "## 路径诊断",
            "",
            "至少一条网络存在不止一条可达铜路，长度采用最短中心线路径。",
        ])

    lines.extend(["", "## 说明", ""])
    lines.extend("- {}".format(note) for note in report["notes"])
    if report.get("projectUuid"):
        lines.extend([
            "",
            "工程 {} · PCB {}".format(
                report["projectUuid"], report.get("pcbUuid", "")
            ),
        ])
    lines.append("")
    return "\n".join(lines)
