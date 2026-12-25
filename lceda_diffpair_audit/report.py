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


GRADES = {"high": "高", "unknown": "未测定", "review": "复核", "routine": "常规"}


def render_scan_markdown(report):
    summary = report["summary"]
    source = "EDA 登记的差分网络" if report["source"] == "eda" else "端点清单"
    lines = [
        "# 整板差分路径扫描",
        "",
        "按{}扫描 {} 组，已测 {} 组，测量失败 {} 组，待指定端点 {} 组。".format(
            source, summary["total"], summary["measured"], summary["errors"], summary["pending"]
        ),
        "",
        "工程 {} · PCB {} · 中心线间距阈值 {:.3f} mm · 最大步长 {:.3f} mm · 长度差阈值 {:.3f} mm。".format(
            report["projectUuid"], report["pcbUuid"], report["thresholdMm"], report["sampleStepMm"],
            report["riskPolicy"]["reviewLengthDeltaMm"]),
        "",
        "| 差分对 | 复核优先级 | P/N 长度差 (mm) | 最大同层间距 (mm) | 过孔数 P/N | 双向超限区段 P/N |",
        "|---|---|---:|---:|---:|---:|",
    ]
    grades = {"high": "高", "review": "复核", "routine": "常规", "unknown": "未测定"}
    grade_order = {"high": 0, "review": 1, "unknown": 2, "routine": 3}
    pairs = sorted(report["pairs"], key=lambda item: (
        grade_order[item["risk"]["grade"]],
        -(item["risk"].get("maximumGapMm") or 0),
        item["name"],
    ))
    for pair in pairs:
        risk = pair["risk"]
        name = _escape(pair["name"])
        if pair["status"] == "error":
            lines.append("| {} | 未测定 · 输入或路径错误 | — | — | — | — |".format(name))
            continue
        metrics = pair["metrics"]
        gap = risk.get("maximumGapMm")
        lines.append("| {} | {} | {:.4f} | {} | {} / {} | {} / {} |".format(
            name, grades[risk["grade"]], metrics["lengthDeltaMm"],
            "—" if gap is None else "{:.3f}".format(gap),
            metrics["positiveViaCount"], metrics["negativeViaCount"],
            metrics["forwardIntervals"], metrics["reverseIntervals"],
        ))
    if report["pending"]:
        lines.extend([
            "", "## 待指定端点", "",
            "这些 EDA 差分网络存在多分支或端点数不匹配。请根据原理图指定两边的起终点。",
            "", "| 网络对 | P 候选焊盘 | N 候选焊盘 |", "|---|---|---|",
        ])
        for item in report["pending"]:
            lines.append("| {} | {} | {} |".format(
                _escape(item["name"]), _escape("、".join(item["positivePads"]) or "—"),
                _escape("、".join(item["negativePads"]) or "—"),
            ))
    lines.extend([
        "", "## 判读", "",
        "无法解析的焊盘或路径列为未测定。它们可能涉及模型尚未覆盖的几何或连接方式，不能据此断言 PCB 断路。",
        "",
        "已测路径中，多条可达路径或 P/N 过孔数不同列为高优先级。同层间距超阈值、长度差达到阈值、缺少同层对侧走线或无可比较采样点列为复核。",
        "",
        "几何优先级不代表阻抗、时序、串扰或制造合格结论。",
    ])
    for pair in pairs:
        risk = pair["risk"]
        if risk["findings"]:
            lines.extend(["", "### " + _escape(pair["name"]), ""])
            lines.extend("- " + _escape(item) for item in risk["findings"])
            peak = risk.get("peak")
            if peak:
                lines.append("- 最大超限采样点在 {} 层坐标 {} mm，区段 {}。".format(
                    _escape(peak["layer"]), _point(peak["pointMm"]), peak["interval"],
                ))
    return chr(10).join(lines + [""])


def render_comparison_markdown(report):
    lines = [
        "# PCB 改版前后差异",
        "",
        "扫描 {} 组差分对，{} 组结果发生变化。几何指标或等级改善 {} 组、升高 {} 组。".format(
            report["summary"]["total"], report["summary"]["changed"],
            report["summary"]["improved"], report["summary"]["worsened"],
        ),
        "",
        "| 差分对 | 变化 | 前后优先级 | 长度差变化 (mm) | 最大间距变化 (mm) | 路径变化 |",
        "|---|---|---|---:|---:|---|",
    ]
    labels = {
        "added": "新增", "removed": "移除", "improved": "改善",
        "worsened": "升高", "changed": "数据变化", "unchanged": "无变化",
    }
    for item in sorted(report["pairs"], key=lambda entry: entry["change"] == "unchanged"):
        before = GRADES.get(item.get("riskBefore"), "—")
        after = GRADES.get(item.get("riskAfter"), "—")
        length = item.get("lengthDeltaChangeMm")
        gap = item.get("maximumGapChangeMm")
        route_change = item.get("routeChanged")
        if route_change is None:
            routes = "—"
        else:
            changed_routes = [
                role for role, changed in
                (("P", route_change["positive"]), ("N", route_change["negative"]))
                if changed
            ]
            routes = "/".join(changed_routes) or "—"
        lines.append("| {} | {} | {} → {} | {} | {} | {} |".format(
            _escape(item["name"]), labels[item["change"]], before, after,
            "—" if length is None else "{:+.4f}".format(length),
            "—" if gap is None else "{:+.3f}".format(gap),
            routes,
        ))
    for item in report["pairs"]:
        errors = ["{} {}".format(label, item[key]["error"]) for label, key in
                  (("改前", "before"), ("改后", "after")) if item.get(key) and item[key].get("error")]
        if errors:
            lines.extend(["", "{} · {}".format(_escape(item["name"]), _escape(" / ".join(errors)))])
    lines.extend([
        "",
        "变化量按改版后减改版前计算。负值表示长度差或最大间距缩小。",
        "",
        "同级时按最大间距、长度差、过孔数差、单侧层数和多路径提示判断方向。有增有减或仅路径形状改变时记为数据变化。",
        "",
    ])
    return "\n".join(lines)
