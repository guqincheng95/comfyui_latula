import { isLink } from './workflow.js'

const nodeLimit = 1500
const text = value => typeof value === 'string' ? value : undefined
const vector = (value, length) => {
  const items = Array.from({ length }, (_, index) => value?.[index] ?? value?.[String(index)])
  return items.every(Number.isFinite) ? items : undefined
}
const ports = entries => Array.isArray(entries) ? entries.slice(0, 256).map(port => ({
  name: text(port?.label) || text(port?.localized_name) || text(port?.name),
  type: text(port?.type),
})) : []
const noteType = /^(note|markdownnote|label \(rgthree\)|孤海注释)$/i

function diagram(raw) {
  if (!Array.isArray(raw?.nodes) || !raw.nodes.length || raw.nodes.length > nodeLimit) {
    throw new Error('请选择含有 1–1500 个节点的普通 ComfyUI 画布 JSON')
  }
  const nodes = Object.fromEntries(raw.nodes.map(node => {
    const id = String(node?.id ?? '')
    if (!id || ['__proto__', 'prototype', 'constructor'].includes(id)) throw new Error('画布节点缺少有效的编号')
    return [id, {
      title: text(node.title), type: text(node.type), mode: node.mode || 0,
      pos: vector(node.pos, 2), size: vector(node.size, 2),
      inputs: ports(node.inputs), outputs: ports(node.outputs),
      note: noteType.test(node.type) ? text(node.widgets_values?.[0])?.slice(0, 12000) : undefined,
    }]
  }))
  const links = (Array.isArray(raw.links) ? raw.links : []).flatMap(link => {
    const [id, origin, output, target, input, type] = Array.isArray(link) ? link
      : [link?.id, link?.origin_id, link?.origin_slot, link?.target_id, link?.target_slot, link?.type]
    if (!Object.hasOwn(nodes, String(origin)) || !Object.hasOwn(nodes, String(target))
      || !Number.isInteger(output) || output < 0 || !Number.isInteger(input) || input < 0) return []
    return [{ id: String(id), from: String(origin), out: output, to: String(target), in: input, type: text(type) }]
  })
  const groups = (Array.isArray(raw.groups) ? raw.groups : []).flatMap((group, index) => {
    const bounds = vector(group.bounding, 4)
    if (!bounds || bounds[2] <= 0 || bounds[3] <= 0) return []
    const [x, y, w, h] = bounds
    return [{
      id: String(index), title: text(group.title) || '模块 ' + (index + 1), bounds,
      nodes: Object.entries(nodes).filter(([, node]) => node.pos && node.pos[0] >= x
        && node.pos[1] >= y && node.pos[0] <= x + w && node.pos[1] <= y + h).map(([id]) => id),
    }]
  })
  return { nodes, links, groups }
}

export function readCanvasWorkflow(value) {
  return Array.isArray(value?.nodes) ? value : Array.isArray(value?.workflow?.nodes) ? value.workflow : null
}

export function parseCanvasMetadata(raw) {
  const canvas = readCanvasWorkflow(typeof raw === 'string' ? JSON.parse(raw) : raw)
  const result = diagram(canvas)
  const definitions = canvas.definitions?.subgraphs
  const subgraphs = Object.fromEntries((Array.isArray(definitions) ? definitions : []).filter(item => item.id && item.nodes?.length)
    .map(item => [item.id, {
      ...diagram(item), title: text(item.name), inputs: ports(item.inputs), outputs: ports(item.outputs),
      inputId: String(item.inputNode?.id ?? -10), outputId: String(item.outputNode?.id ?? -20),
      boundaryLinks: (item.links || []).filter(link => link.origin_id === item.inputNode?.id || link.target_id === item.outputNode?.id)
        .map(link => ({ id: String(link.id), from: String(link.origin_id), to: String(link.target_id), out: link.origin_slot, in: link.target_slot, type: text(link.type) })),
    }]))
  return { ...result, subgraphs }
}

const exportSuffix = /(?:[\s_.+-]+(api([\s_-]*format)?|canvas|workflow|普通画布|画布|普通工作流|工作流)|\s*\((api([\s_-]*format)?|canvas|workflow|普通画布|画布|普通工作流|工作流)\))$/i

export function workflowDisplayName(name) {
  const title = name.normalize('NFKC').trim()
  const stem = title.replace(exportSuffix, '')
  return (stem === title ? title.replace(/(.)(?:API|画布)$/, '$1') : stem).trim()
}

export function normalizedWorkflowName(name) {
  return workflowDisplayName(name).replace(/[\s_()]+/g, '').toLowerCase()
}

function canvasNodeFor(canvas, id) {
  if (Object.hasOwn(canvas.nodes, id)) return canvas.nodes[id]
  const [parent, ...parts] = id.split(':')
  if (!parts.length) return undefined
  const subgraph = canvas.subgraphs?.[canvas.nodes[parent]?.type]
  return subgraph && canvasNodeFor({ ...subgraph, subgraphs: canvas.subgraphs }, parts.join(':'))
}

// The API export is the reference for what can run. A canvas pairs with it only when enough of the
// API nodes exist in the canvas with the same type, and few canvas nodes that should run are missing
// from the API. Different workflows often share small node IDs, so type clashes count against the pair.
export const CANVAS_MATCH_MIN = 0.8
const CLASH_MAX = 0.1
const frontendOnly = /^(reroute|primitivenode|note|markdownnote|label \(rgthree\)|孤海注释|fast groups (muter|bypasser) \(rgthree\))$/i

export function compareCanvasToApi(graph, canvas) {
  const ids = Object.keys(graph)
  const shared = ids.filter(id => canvasNodeFor(canvas, id))
  const clashes = shared.filter(id => { const type = canvasNodeFor(canvas, id).type; return type && type !== graph[id].class_type })
  const apiScore = ids.length ? (shared.length - clashes.length) / ids.length : 0
  const expected = Object.entries(canvas.nodes || {}).filter(([, node]) => !node.mode && !node.note && node.type
    && !frontendOnly.test(node.type) && !canvas.subgraphs?.[node.type])
  const canvasScore = expected.length ? expected.filter(([id]) => graph[id]).length / expected.length : 1
  const clash = shared.length ? clashes.length / shared.length : 1
  const score = Math.min(apiScore, canvasScore)
  const states = ids.flatMap(id => {
    const node = canvasNodeFor(canvas, id), mode = ({ 2: 'muted', 4: 'bypass' })[node?.mode]
    return mode ? [{ id, mode, title: node.title || graph[id]._meta?.title || graph[id].class_type }] : []
  })
  return { ok: shared.length >= Math.min(ids.length, 2) && score >= CANVAS_MATCH_MIN && clash <= CLASH_MAX, score, apiScore, canvasScore, clash, states }
}

export function compatibleCanvas(graph, canvas) {
  return compareCanvasToApi(graph, canvas).ok
}

export function canvasMatchError(graph, canvas) {
  const result = compareCanvasToApi(graph, canvas)
  if (result.ok) return ''
  const percent = value => Math.round(value * 100) + '%'
  return '画布与 API 节点不匹配（重合度 ' + percent(result.score) + '，需要至少 ' + percent(CANVAS_MATCH_MIN) + '），不像同一个工作流，请核对文件'
}

// Canvas wins when the two files disagree on bypass / mute: returns the states to apply to the API run.
export function canvasNodeStates(graph, canvas) {
  return compareCanvasToApi(graph, canvas).states
}

export function openCanvasScope(canvas, path) {
  let scope = canvas
  for (const id of path) scope = canvas?.subgraphs?.[scope?.nodes?.[id]?.type]
  if (!scope || !path.length) return scope
  const xs = Object.values(scope.nodes).map(node => node.pos?.[0] || 0)
  const ys = Object.values(scope.nodes).map(node => node.pos?.[1] || 0)
  const y = Math.min(...ys)
  return {
    ...scope,
    nodes: {
      ...scope.nodes,
      [scope.inputId]: { title: '子图输入', type: '输入', pos: [Math.min(...xs) - 340, y], inputs: [], outputs: scope.inputs },
      [scope.outputId]: { title: '子图输出', type: '输出', pos: [Math.max(...xs) + 540, y], inputs: scope.outputs, outputs: [] },
    },
    links: [...scope.links, ...scope.boundaryLinks],
  }
}

export function buildCanvasScene(graph = {}, scope, prefix = '', definitions = {}) {
  const raw = scope?.nodes || {}
  const records = Object.entries(graph).filter(([id]) => id.startsWith(prefix) && !id.slice(prefix.length).includes(':'))
  const api = new Map(records.map(([id, node]) => [id.slice(prefix.length), node]))
  const nodes = new Map(Object.entries(raw))
  for (const [id, node] of api) if (!nodes.has(id)) nodes.set(id, { type: node.class_type, title: node._meta?.title })
  const inputs = new Map()
  const apiLinks = []
  for (const [apiId, node] of records) {
    const to = apiId.slice(prefix.length)
    const entries = Object.entries(node.inputs).filter(([, value]) => isLink(value, graph))
    inputs.set(to, entries.map(([name]) => ({ name })))
    for (const [slot, [name, value]] of entries.entries()) {
      const [apiFrom, output] = value
      const from = String(apiFrom).slice(prefix.length)
      if (!String(apiFrom).startsWith(prefix) || !nodes.has(from)) continue
      const port = raw[to]?.inputs?.findIndex(input => input.name === name) ?? -1
      apiLinks.push({ id: apiId + ':' + name, from, out: output, to, in: port < 0 ? slot : port })
    }
  }
  // Keep the editor wiring where the saved canvas contains both endpoints.
  const links = scope?.links ? [...scope.links, ...apiLinks.filter(link => !raw[link.from] || !raw[link.to])] : apiLinks
  const incoming = new Map()
  for (const { from, to } of links) {
    if (!incoming.has(to)) incoming.set(to, [])
    incoming.get(to).push(from)
  }
  const depths = new Map(), rows = new Map(), visiting = new Set()
  function depth(id) {
    if (depths.has(id)) return depths.get(id)
    if (visiting.has(id) || visiting.size >= 128) return 0
    visiting.add(id)
    const value = Math.max(0, ...(incoming.get(id) || []).map(from => depth(from) + 1))
    visiting.delete(id)
    depths.set(id, value)
    return value
  }
  const rawRight = Math.max(0, ...Object.values(raw).filter(n => n.pos).map(n => n.pos[0] + Math.max(210, n.size?.[0] || 0))) + 120
  const result = []
  for (const [id, node] of nodes) {
    const apiNode = api.get(id)
    const runnable = !!apiNode && (!node.type || node.type === apiNode.class_type)
    const column = node.pos ? 0 : depth(id)
    const inPorts = node.inputs || inputs.get(id) || []
    const outPorts = node.outputs || (apiNode ? [{ type: '输出' }] : [])
    const subgraph = Boolean(definitions[node.type])
    const rowsCount = Math.max(1, inPorts.length, outPorts.length)
    const h = Math.max(76, 60 + rowsCount * 17, node.note ? 142 : 0)
    const [x, y] = node.pos || [(scope ? rawRight : 30) + column * 320, rows.get(column) || 32]
    if (!node.pos) rows.set(column, y + h + 48)
    result.push({
      id, execId: runnable ? prefix + id : null, subgraph, note: node.note, mode: node.mode,
      title: node.title || apiNode?._meta?.title || definitions[node.type]?.title || node.type || '节点 ' + id,
      type: subgraph ? '子图' : node.type, x, y, w: Math.min(460, Math.max(196, node.size?.[0] || 224)), h,
      inputs: inPorts, outputs: outPorts,
    })
  }
  const placed = new Map(result.map(node => [node.id, node]))
  const groups = (scope?.groups || []).flatMap(group => {
    if (group.bounds) return [group]
    const members = (group.nodes || []).map(id => placed.get(id)).filter(Boolean)
    if (!members.length) return []
    const x = Math.min(...members.map(node => node.x)) - 24
    const y = Math.min(...members.map(node => node.y)) - 42
    const w = Math.max(...members.map(node => node.x + node.w)) - x + 24
    const h = Math.max(...members.map(node => node.y + node.h)) - y + 24
    return [{ ...group, bounds: [x, y, w, h] }]
  })
  return { nodes: result, links, groups }
}
