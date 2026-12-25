if (!__CLI__.args || !__CLI__.args.projectUuid || !__CLI__.args.boardUuid) {
  throw new Error("projectUuid and boardUuid are required");
}

if (!(await eda.sys_Environment.isOnlineMode())) {
  throw new Error("The selected EDA session is offline");
}

const project = await eda.dmt_Project.getCurrentProjectInfo();
if (!project || project.uuid !== __CLI__.args.projectUuid) {
  throw new Error("The EDA session is not open on the requested project");
}

const board = await eda.dmt_Pcb.getCurrentPcbInfo();
if (!board || board.uuid !== __CLI__.args.boardUuid) {
  throw new Error("The EDA session is not open on the requested PCB");
}

const marker = __CLI__.args.marker;
if (marker) {
  const currentTab = await eda.dmt_SelectControl.getCurrentDocumentInfo();
  if (!currentTab || !currentTab.tabId || currentTab.uuid !== board.uuid ||
      (currentTab.parentProjectUuid && currentTab.parentProjectUuid !== project.uuid)) {
    throw new Error("Focus the requested PCB tab before locating a measurement");
  }
  const { peak, nearest, layerId, sourceNet, oppositeNet } = marker;
  const validPoint = p => Array.isArray(p) && p.length === 2 && p.every(Number.isFinite);
  if (!validPoint(peak) || !validPoint(nearest) || !Number.isInteger(layerId) ||
      !sourceNet || !oppositeNet || sourceNet === oppositeNet) {
    throw new Error("Invalid interval geometry");
  }

  // Both ends must still touch the expected tracks in the live document.
  const tracks = await eda.pcb_PrimitiveLine.getAll();
  function onTrack(point, net) {
    return tracks.some(track => {
      if (track.getState_Net() !== net || track.getState_Layer() !== layerId) return false;
      const ax = track.getState_StartX();
      const ay = track.getState_StartY();
      const dx = track.getState_EndX() - ax;
      const dy = track.getState_EndY() - ay;
      const x = point[0] / 0.0254 - ax;
      const y = point[1] / 0.0254 - ay;
      const t = Math.max(0, Math.min(1, (x * dx + y * dy) / (dx * dx + dy * dy || 1)));
      return Math.hypot(x - t * dx, y - t * dy) < 0.005;
    });
  }
  if (!onTrack(peak, sourceNet) || !onTrack(nearest, oppositeNet)) {
    throw new Error("Track geometry changed. Run the audit again.");
  }

  const [startX, startY] = peak.map(v => v / 0.0254);
  const [endX, endY] = nearest.map(v => v / 0.0254);
  const markers = [
    { type: "circle", x: startX, y: startY, r: 9 },
    { type: "line", startX, startY, endX, endY },
    { type: "circle", x: endX, y: endY, r: 4 }
  ];
  const finalTab = await eda.dmt_SelectControl.getCurrentDocumentInfo();
  if (finalTab?.tabId !== currentTab.tabId || finalTab.uuid !== board.uuid ||
      !(await eda.sys_Environment.isOnlineMode()) ||
      (await eda.dmt_Project.getCurrentProjectInfo())?.uuid !== project.uuid) {
    throw new Error("The active document changed during measurement");
  }
  if (!(await eda.pcb_Layer.selectLayer(layerId))) {
    throw new Error("EDA could not select the measured layer");
  }
  // Fit both marker circles and leave context around short gaps. In 4.1.128
  // auto-zoom on a vertical marker can leave the whole board in view.
  const spanMil = Math.max(Math.abs(endX - startX), Math.abs(endY - startY));
  const scale = Math.min(50, 2200 / (spanMil + 20));
  const bounds = await eda.dmt_EditorControl.zoomTo(
    (startX + endX) / 2, (startY + endY) / 2, scale, currentTab.tabId
  );
  if (!bounds) throw new Error("EDA could not center the measured interval");
  const shown = await eda.dmt_EditorControl.generateIndicatorMarkers(
    markers, { r: 255, g: 138, b: 25, alpha: 1 }, 2, false, currentTab.tabId
  );
  if (!shown) throw new Error("EDA could not display the PCB indicator markers");
  return { projectUuid: project.uuid, pcbUuid: board.uuid, shown: true };
}

const [lines, vias, pads, components, layers, arcs] = await Promise.all([
  eda.pcb_PrimitiveLine.getAll(),
  eda.pcb_PrimitiveVia.getAll(),
  eda.pcb_PrimitivePad.getAll(),
  eda.pcb_PrimitiveComponent.getAll(),
  eda.pcb_Layer.getAllLayers(),
  eda.pcb_PrimitiveArc.getAll()
]);

function findEndpoint(wanted) {
  const component = components.find(
    item => item.getState_Designator() === wanted.designator
  );
  if (!component) {
    throw new Error("Component not found: " + wanted.designator);
  }

  const references = component.getState_Pads().filter(
    item => item.padNumber === wanted.padNumber
  );
  if (references.length !== 1) {
    throw new Error(
      "Pad is missing or ambiguous: " +
      wanted.designator + "." + wanted.padNumber
    );
  }
  const reference = references[0];

  if (!reference.net) {
    throw new Error(
      "The selected pad has no net: " +
      wanted.designator + "." + wanted.padNumber
    );
  }

  const candidates = pads.filter(item =>
    item.getState_PrimitiveId().endsWith(reference.primitiveId) &&
    item.getState_PadNumber() === reference.padNumber &&
    item.getState_Net() === reference.net
  );

  candidates.sort((left, right) => {
    const leftDistance = Math.hypot(
      left.getState_X() - component.getState_X(),
      left.getState_Y() - component.getState_Y()
    );
    const rightDistance = Math.hypot(
      right.getState_X() - component.getState_X(),
      right.getState_Y() - component.getState_Y()
    );
    return leftDistance - rightDistance;
  });

  if (candidates.length === 0) {
    throw new Error(
      "Could not resolve copper for " +
      wanted.designator + "." + wanted.padNumber
    );
  }

  const selected = candidates[0];
  const next = candidates[1];
  if (next && next.getState_Layer() === selected.getState_Layer()) {
    const selectedDistance = Math.hypot(
      selected.getState_X() - component.getState_X(),
      selected.getState_Y() - component.getState_Y()
    );
    const nextDistance = Math.hypot(
      next.getState_X() - component.getState_X(),
      next.getState_Y() - component.getState_Y()
    );
    if (Math.abs(selectedDistance - nextDistance) < 0.001) {
      throw new Error(
        "Copper pad resolution is ambiguous for " +
        wanted.designator + "." + wanted.padNumber
      );
    }
  }

  const layerId = selected.getState_Layer();
  if (layerId === 12 && (!selected.getState_Hole() || !selected.getState_Metallization())) {
    throw new Error("A multilayer endpoint must have a plated hole: " + reference.padNumber);
  }
  return {
    label: wanted.designator + "." + wanted.padNumber,
    designator: wanted.designator,
    padNumber: reference.padNumber,
    net: reference.net,
    layerId,
    ...(layerId === 12 ? { platedThrough: true } : {}),
    xMm: selected.getState_X() * 0.0254,
    yMm: selected.getState_Y() * 0.0254
  };
}

let labels = __CLI__.args.pins;
let differentialPairs;
if (__CLI__.args.autoPairs) {
  const configured = await eda.pcb_Drc.getAllDifferentialPairs();
  if (!configured || typeof configured !== "object") {
    throw new Error("EDA did not return its differential pair definitions");
  }
  const records = Array.isArray(configured) ? configured : Object.entries(configured)
    .map(([key, value]) => ({...value, name: value?.name || key}));
  differentialPairs = records.map(({name, positiveNet, negativeNet}) => {
    if (!name || !positiveNet || !negativeNet || positiveNet === negativeNet) {
      throw new Error("Unrecognized EDA differential pair definition");
    }
    return {name, positiveNet, negativeNet};
  });
  const nets = new Set(differentialPairs.flatMap(p => [p.positiveNet, p.negativeNet]));
  labels = components.flatMap(component => component.getState_Pads()
    .filter(p => nets.has(p.net))
    .map(p => ({designator: component.getState_Designator(), padNumber: p.padNumber, net: p.net})));
} else if (!Array.isArray(labels) || (!__CLI__.args.batch && labels.length !== 4)) {
  throw new Error("Supply the requested endpoint labels");
}
const endpoints = [];
const seen = new Set();
for (const wanted of labels) {
  const label = wanted.designator + "." + wanted.padNumber;
  if (seen.has(label)) continue;
  seen.add(label);
  try {
    endpoints.push(findEndpoint(wanted));
  } catch (error) {
    if (!__CLI__.args.batch) throw error;
    endpoints.push({...wanted, label, resolutionError: error.message});
  }
}
const selectedNets = new Set(endpoints.map(item => item.net).filter(Boolean));
const curvedSegments = arcs.filter(item =>
  selectedNets.has(item.getState_Net())
);
const unsupportedNets = Array.from(new Set(
  curvedSegments.map(item => item.getState_Net())
));

const active = await eda.dmt_SelectControl.getCurrentDocumentInfo();
if (active?.uuid !== board.uuid || !(await eda.sys_Environment.isOnlineMode()) ||
    (await eda.dmt_Project.getCurrentProjectInfo())?.uuid !== project.uuid) {
  throw new Error("The active document changed during measurement");
}
return {
  projectUuid: project.uuid,
  pcbUuid: board.uuid,
  projectTitle: project.title || "",
  boardTitle: board.title || "",
  sourceUnits: "EDA internal units converted from mil to mm",
  layers: layers
    .filter(item => item.layerStatus !== 0 && (item.type === "SIGNAL" || item.type === "PLANE"))
    .map(item => ({ id: item.id, name: item.name, type: item.type })),
  endpoints,
  ...(differentialPairs ? {differentialPairs} : {}),
  unsupportedNets,
  segments: lines
    .filter(item => selectedNets.has(item.getState_Net()))
    .map(item => ({
      id: item.getState_PrimitiveId(),
      net: item.getState_Net(),
      layerId: item.getState_Layer(),
      aMm: [
        item.getState_StartX() * 0.0254,
        item.getState_StartY() * 0.0254
      ],
      bMm: [
        item.getState_EndX() * 0.0254,
        item.getState_EndY() * 0.0254
      ]
    })),
  vias: vias
    .filter(item => selectedNets.has(item.getState_Net()))
    .map(item => ({
      id: item.getState_PrimitiveId(),
      net: item.getState_Net(),
      xMm: item.getState_X() * 0.0254,
      yMm: item.getState_Y() * 0.0254,
      viaType: item.getState_ViaType()
    }))
};
