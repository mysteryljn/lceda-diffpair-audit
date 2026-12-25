"use strict";

const byId = id => document.getElementById(id);
const pair = byId("pair");
const layer = byId("layer");
const limit = byId("limit");
const plot = document.querySelector("canvas");
const context = plot.getContext("2d");
const colors = ["#45e4bc", "#8bb5ff"];
let report;
let routes;
let names;
let activePeak;
let direction = "P";
let samples;
let localReport;
let transform;

for (const key of Object.keys(kvm)) pair.add(new Option(key, key));
pair.value = "USB_DBG-B";

function number(value) {
  return value.toFixed(5) + " mm";
}

function element(tag, text, className = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = className;
  return node;
}

function selected(id) {
  return layer.value === "all" || layer.value === String(id);
}

function loadReport() {
  report = pair.value === "local" ? localReport : kvm[pair.value];
  routes = [report.positive, report.negative];
  names = new Map();
  const paths = byId("paths");
  paths.replaceChildren();
  const messages = [];
  routes.forEach((route, index) => {
    for (const item of route.layerLengthMm) names.set(item.id, item.name);
    const row = element("div", "", "route");
    const top = element("div", "", "row");
    top.append(element("b", (index ? "N · " : "P · ") + route.net),
      element("span", number(route.lengthMm), "numeric"));
    row.append(top, element("small", route.start + " → " + route.end + " · " + route.viaCount + " 个过孔"),
      element("small", route.layerSequence.join(" → ")));
    paths.append(row);
    if (route.unpairedLayers.length) messages.push(route.net + " 在 " + route.unpairedLayers.join("、") + " 缺少同层对侧走线。");
    if (route.alternativeRouteExists) messages.push(route.net + " 存在多条路径，图中显示最短路径。");
  });
  byId("source").textContent = pair.value === "local" ? "本地报告 · 在浏览器内读取" : "嘉立创 EDA 专业版 · KVM 六层板 · 13 对信号 / 15 组端点";
  byId("delta").textContent = number(report.lengthDeltaMm);
  byId("messages").textContent = messages.join(" ");
  byId("step").textContent = "步长 " + report.sampleStepMm + " mm";
  layer.replaceChildren(new Option("全部图层", "all"));
  for (const [id, name] of names) {
    if (routes.some(route => route.tracks.some(track => track[0] === id))) layer.add(new Option(name, id));
  }
  const largest = [report.samples, report.reverseSamples || []].reduce(
    (maximum, points) => points.reduce((value, point) => Math.max(value, point[3] || 0), maximum),
    Math.max(2, report.thresholdMm)
  );
  limit.max = Math.ceil(largest);
  limit.step = Number.isInteger(report.thresholdMm * 100) ? "0.01" : "any";
  limit.value = report.thresholdMm;
  direction = "P";
  refresh();
}

function sections(points, threshold) {
  const peaks = [];
  let peak = null;
  for (const point of points) {
    if (point[3] === null || point[3] <= threshold) {
      peak = null;
      continue;
    }
    if (!peak || peak[0] !== point[0]) {
      peaks.push(point);
      peak = point;
    } else if (point[3] > peak[3]) {
      peak = point;
      peaks[peaks.length - 1] = point;
    }
  }
  return peaks.map((point, index) => ({ point, index: index + 1 }))
    .filter(item => selected(item.point[0]));
}

function nearestPoint([layerId, x, y], tracks) {
  let best;
  let gap = Infinity;
  for (const [id, x1, y1, x2, y2] of tracks) {
    if (id !== layerId) continue;
    const dx = x2 - x1;
    const dy = y2 - y1;
    const fraction = ((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy || 1);
    const t = Math.max(0, Math.min(1, fraction));
    const point = [x1 + t * dx, y1 + t * dy];
    const distance = Math.hypot(point[0] - x, point[1] - y);
    if (distance < gap) {
      gap = distance;
      best = point;
    }
  }
  return best;
}

function refresh() {
  activePeak = null;
  const threshold = Number(limit.value);
  const precision = Math.max(2, (limit.value.split(".")[1] || "").length);
  document.querySelector("output").textContent = threshold.toFixed(precision) + " mm";
  const forward = sections(report.samples, threshold);
  const reverse = report.reverseSamples ? sections(report.reverseSamples, threshold) : [];
  const reversed = direction === "N";
  const peaks = reversed ? reverse : forward;
  samples = reversed ? report.reverseSamples : report.samples;
  byId("forward").textContent = "P → N · " + forward.length;
  byId("reverse").textContent = report.reverseSamples ? "N → P · " + reverse.length : "N → P · 旧版缺少数据";
  byId("forward").setAttribute("aria-pressed", String(!reversed));
  byId("reverse").setAttribute("aria-pressed", String(reversed));
  byId("reverse").disabled = !report.reverseSamples;
  const list = byId("peaks");
  list.replaceChildren();
  byId("count").textContent = "超阈值区段 · " + peaks.length;
  byId("worst").disabled = peaks.length === 0;
  let largest;
  for (const { point, index } of peaks) {
    const button = element("button", "");
    const label = direction + ":" + index;
    button.dataset.interval = label;
    button.append(element("span", label, "ref"), element("span", names.get(point[0])),
      element("span", point[1].toFixed(2) + ", " + point[2].toFixed(2)),
      element("b", point[3].toFixed(3) + " mm"));
    button.onclick = () => {
      list.querySelector(".active")?.classList.remove("active");
      activePeak = { point, label, nearest: nearestPoint(point, routes[reversed ? 0 : 1].tracks) };
      button.classList.add("active");
      draw();
    };
    list.append(button);
    if (!largest || point[3] > largest.distance) largest = { button, distance: point[3] };
  }
  byId("worst").onclick = () => focusInterval(largest?.button);
  if (!peaks.length) {
    const comparable = samples.some(sample => selected(sample[0]) && sample[3] !== null);
    list.append(element("p", comparable ? "可比较的采样点都在阈值内。" : "本层缺少可比较的同层路径。"));
  }
  list.scrollTop = 0;
  draw();
}

function focusInterval(button) {
  if (!button) return;
  button.click();
  const list = byId("peaks");
  list.scrollTop = button.offsetTop - (list.clientHeight - button.offsetHeight) / 2;
}

function draw() {
  const width = plot.clientWidth;
  const height = plot.clientHeight;
  if (width <= 80 || height <= 90) return;
  const ratio = window.devicePixelRatio || 1;
  plot.width = width * ratio;
  plot.height = height * ratio;
  context.scale(ratio, ratio);
  const xs = [], ys = [];
  for (const route of routes) {
    for (const [, x1, y1, x2, y2] of route.tracks) {
      xs.push(x1, x2);
      ys.push(y1, y2);
    }
  }
  const xmin = Math.min(...xs), xmax = Math.max(...xs);
  const ymin = Math.min(...ys), ymax = Math.max(...ys);
  const zoom = Math.min((width - 80) / Math.max(1, xmax - xmin), (height - 90) / Math.max(1, ymax - ymin));
  const ox = (width - zoom * (xmin + xmax)) / 2;
  const oy = (height + zoom * (ymin + ymax)) / 2;
  transform = { zoom, ox, oy };
  const X = x => ox + x * zoom;
  const Y = y => oy - y * zoom;
  const unit = Math.pow(10, Math.ceil(Math.log10(25 / zoom)));
  byId("scale").textContent = "网格 " + unit + " mm";
  context.fillStyle = "#34505f";
  const grid = unit * zoom;
  for (let x = ox % grid; x < width; x += grid) {
    for (let y = oy % grid; y < height; y += grid) context.fillRect(x, y, 1.75, 1.75);
  }
  function dot(x, y, radius, fill, stroke) {
    context.beginPath();
    context.arc(X(x), Y(y), radius, 0, Math.PI * 2);
    context.fillStyle = fill;
    context.fill();
    if (stroke) {
      context.strokeStyle = stroke;
      context.lineWidth = 2;
      context.stroke();
    }
  }
  context.lineCap = "round";
  for (const visible of [false, true]) {
    routes.forEach((route, index) => {
      context.strokeStyle = visible ? colors[index] : "#283f50";
      context.lineWidth = visible ? 3.5 : 2;
      context.beginPath();
      for (const [id, x1, y1, x2, y2] of route.tracks) {
        if (selected(id) !== visible) continue;
        context.moveTo(X(x1), Y(y1));
        context.lineTo(X(x2), Y(y2));
      }
      context.stroke();
    });
  }
  routes.forEach((route, index) => {
    const tracks = route.tracks;
    for (let i = 1; i < tracks.length; i++) {
      const [id, x, y] = tracks[i];
      const prev = tracks[i - 1][0];
      if (id !== prev && (selected(id) || selected(prev))) dot(x, y, 5, "#0d1d29", colors[index]);
    }
    for (const [label, coords, track] of [[route.start, route.startPointMm, tracks[0]], [route.end, route.endPointMm, tracks[tracks.length - 1]]]) {
      if (!selected(track[0])) continue;
      const [x, y] = coords;
      dot(x, y, 6, colors[index], "#0d1d29");
      context.font = "bold 13px Consolas, monospace";
      context.fillStyle = colors[index];
      context.textAlign = X(x) > width - 65 ? "right" : "left";
      const sign = context.textAlign === "left" ? 1 : -1;
      const startLabel = label === route.start;
      const labelY = Y(y) + (index ? 20 : -15);
      const alignLeft = startLabel && X(x) > 57 && X(x) < width / 2 && !index;
      const offset = alignLeft ? -9 : 8 * sign;
      if (alignLeft) context.textAlign = "right";
      context.strokeStyle = "#0d1d29";
      context.lineWidth = 4;
      context.strokeText(label, X(x) + offset, labelY);
      context.fillText(label, X(x) + offset, labelY);
    }
  });
  for (const [id, x, y, distance] of samples) {
    if (selected(id) && distance !== null && distance > Number(limit.value)) dot(x, y, 2.5, "#ffae60");
  }
  if (activePeak) {
    const { point, label, nearest } = activePeak;
    const [id, x, y, gap] = point;
    if (nearest) {
      context.save();
      context.strokeStyle = "#ffdc9b";
      context.lineWidth = 2.5;
      context.setLineDash([6, 4]);
      context.beginPath();
      context.moveTo(X(x), Y(y));
      context.lineTo(X(nearest[0]), Y(nearest[1]));
      context.stroke();
      context.restore();
      dot(...nearest, 5, "#0d1d29", "#ffdc9b");
    }
    dot(x, y, 11, "#ffae6030", "#ffae60");
    byId("position").textContent = label + " · " + names.get(id) + " · " +
      x.toFixed(3) + ", " + y.toFixed(3) + " mm · 间距 " + gap.toFixed(4) + " mm";
  } else {
    byId("position").textContent = "移动指针查看坐标";
  }
}

plot.onpointermove = event => {
  if (activePeak || !transform) return;
  const { zoom, ox, oy } = transform;
  byId("position").textContent = "X " + ((event.offsetX - ox) / zoom).toFixed(3) + "   Y " + ((oy - event.offsetY) / zoom).toFixed(3) + " mm";
};
plot.onclick = () => {
  activePeak = null;
  byId("peaks").querySelector(".active")?.classList.remove("active");
  draw();
};

function validate(data) {
  const isPoint = point => Array.isArray(point) && point.length === 2 && point.every(Number.isFinite);
  const isTextList = value => Array.isArray(value) && value.every(text => typeof text === "string");
  function validSamples(points) {
    return Array.isArray(points) && points.every(s => Array.isArray(s) && s.length === 4 &&
      s.slice(0, 3).every(Number.isFinite) && (s[3] === null || (Number.isFinite(s[3]) && s[3] >= 0)));
  }
  if (!Number.isFinite(data.lengthDeltaMm) || !Number.isFinite(data.thresholdMm) || data.thresholdMm < 0 ||
      !Number.isFinite(data.sampleStepMm) || data.sampleStepMm <= 0 || !validSamples(data.samples) ||
      (data.reverseSamples !== undefined && !validSamples(data.reverseSamples))) return false;
  return [data.positive, data.negative].every(r =>
    r && isTextList([r.net, r.start, r.end]) && Number.isFinite(r.viaCount) &&
    Number.isFinite(r.lengthMm) && isPoint(r.startPointMm) && isPoint(r.endPointMm) &&
    isTextList(r.layerSequence) && isTextList(r.unpairedLayers) && Array.isArray(r.layerLengthMm) &&
    r.layerLengthMm.every(item => Number.isFinite(item.id) && typeof item.name === "string") &&
    Array.isArray(r.tracks) && r.tracks.length > 0 && r.tracks.length <= 20000 &&
    r.tracks.every(t => Array.isArray(t) && t.length === 5 && t.every(n => Number.isFinite(n) && Math.abs(n) < 1e7))
  );
}

byId("open").onclick = () => byId("file").click();
byId("file").onchange = async event => {
  const file = event.target.files[0];
  if (!file) return;
  const error = byId("error");
  try {
    if (file.size > 12000000) throw new Error("File too large");
    const data = JSON.parse(await file.text());
    if (!validate(data)) throw new Error("Invalid report");
    localReport = data;
    if (!pair.querySelector('option[value="local"]')) pair.add(new Option("本地报告", "local"));
    pair.value = "local";
    error.hidden = true;
    loadReport();
  } catch {
    error.hidden = false;
    error.textContent = "请打开通过 --with-paths --output 生成的 JSON 报告，文件需小于 12 MB。";
  } finally {
    event.target.value = "";
  }
};
pair.onchange = loadReport;
byId("forward").onclick = () => {
  direction = "P";
  refresh();
};
byId("reverse").onclick = () => {
  direction = "N";
  refresh();
};
layer.onchange = refresh;
limit.oninput = refresh;
// Links refer to built-in snapshots at their original thresholds.
const params = new URLSearchParams(location.search);
const example = params.get("pair");
if (Object.keys(kvm).includes(example)) pair.value = example;
loadReport();
const interval = params.get("peak");
if (example === pair.value && /^[PN]:[1-9]\d*$/.test(interval)) {
  if (interval.startsWith("N:")) byId("reverse").click();
  focusInterval(document.querySelector('[data-interval="' + interval + '"]'));
}
new ResizeObserver(draw).observe(plot);
