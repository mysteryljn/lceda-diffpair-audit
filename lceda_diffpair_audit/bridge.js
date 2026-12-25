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

const labels = __CLI__.args.pins || [];
if (!Array.isArray(labels) || labels.length !== 4) {
  throw new Error("Exactly four endpoint labels are required");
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

const endpoints = labels.map(findEndpoint);
const selectedNets = Array.from(new Set(endpoints.map(item => item.net)));
const curvedSegments = arcs.filter(item =>
  selectedNets.includes(item.getState_Net())
);
if (curvedSegments.length > 0) {
  throw new Error(
    "The selected networks contain curved tracks, which are not supported yet"
  );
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
  segments: lines
    .filter(item => selectedNets.includes(item.getState_Net()))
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
    .filter(item => selectedNets.includes(item.getState_Net()))
    .map(item => ({
      id: item.getState_PrimitiveId(),
      net: item.getState_Net(),
      xMm: item.getState_X() * 0.0254,
      yMm: item.getState_Y() * 0.0254,
      viaType: item.getState_ViaType()
    }))
};
