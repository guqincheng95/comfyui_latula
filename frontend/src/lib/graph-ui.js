import { copy, isLink, assembleWorkflow, materializeGraph } from './workflow.js'

// Capabilities belong to node TYPES, never workflow IDs or node numbers.
// Server object_info is authoritative; these standard capabilities are an offline fallback.
const imageInputs = (prefix, start, count, digits = 0) => Object.fromEntries(Array.from({ length: count }, (_, i) => [prefix + String(i + start).padStart(digits, '0'), ['IMAGE']]))
const FALLBACK = {
  LoadImage: { input: { required: { image: ['STRING'] } }, output: ['IMAGE', 'MASK'] },
  LoadImageGoohai: { input: { required: { image: ['STRING'] } }, output: ['IMAGE', 'MASK', 'STRING'] },
  LoadImageMask: { input: { required: { image: ['STRING'], channel: [['alpha', 'red', 'green', 'blue']] } }, output: ['MASK'] },
  LoraLoader: { input: { required: { model: ['MODEL'], clip: ['CLIP'] } }, output: ['MODEL', 'CLIP'] },
  LoraLoaderModelOnly: { input: { required: { model: ['MODEL'] } }, output: ['MODEL'] },
  TextEncodeQwenImageEditPlus: { input: { optional: { image1: ['IMAGE'], image2: ['IMAGE'], image3: ['IMAGE'], vae: ['VAE'] } }, output: ['CONDITIONING'] },
  TextEncodeQwenImage21: { input: { optional: imageInputs('images.image_', 1, 16) }, output: ['CONDITIONING', 'CONDITIONING', 'LATENT'] },
  TextEncodeQwenImage21GH: { input: { required: { mode: [['填充', '裁剪']], ref_image_size: [['自动', '768', '1024', '1344', '1536', '2048']] }, optional: { ...imageInputs('image_', 1, 10, 2), mask: ['MASK'] } }, output: ['CONDITIONING', 'CONDITIONING', 'LATENT'] },
}
const defs = schema => ({ ...schema?.input?.required, ...schema?.input?.optional })
export function nodeCatalog(graph, server = {}) {
  const result = {}
  for (const [id, node] of Object.entries(graph)) {
    const base = FALLBACK[node.class_type] || {}, remote = server[node.class_type] || {}
    const input = remote.input ? { required: { ...remote.input.required }, optional: { ...remote.input.optional } } : { required: { ...base.input?.required }, optional: { ...base.input?.optional } }
    // V3 autogrow uses a container definition; the class capability expands its concrete API port names.
    if (defs(remote).images && base.input?.optional && !Object.keys(defs(remote)).some(k => k.startsWith('images.'))) Object.assign(input.optional, base.input.optional)
    result[node.class_type] = { ...base, ...remote, input }
    // A dropdown can safely offer names already present in this workflow.
    // It must not pretend these are the server's complete model inventory.
    for (const [name, value] of Object.entries(node.inputs)) {
      if (typeof value !== 'string' || !/(_name|模型|采样器|调度器)$/.test(name) || name === 'filename_prefix') continue
      if (Array.isArray(defs(remote)[name]?.[0])) continue
      const options = [...new Set(Object.values(graph).filter(n => n.class_type === node.class_type).map(n => n.inputs[name]).filter(v => typeof v === 'string'))]
      input.required[name] = [options, { optionSource: '工作流已有值；同步节点定义可获取完整选项' }]
    }
  }
  return result
}
export { parseCanvasMetadata } from './workflow-canvas.js'
// ComfyUI bypass rule: each output takes the first connected input of the same type.
// With no such input the output has no value, so the link is dropped (null) instead of failing.
export function bypassLinks(graph, id, catalog = {}, canvas = {}, outputSlots) {
  const node = graph[id], schema = catalog[node?.class_type], definition = defs(schema)
  if (!node) throw new Error('节点不存在')
  const outputs = schema?.output || canvas.nodes?.[id]?.outputs?.map(p => p.type)
  const used = outputSlots ? [...(outputSlots.get(id) || [])] : [...new Set(Object.values(graph).flatMap(n => Object.values(n.inputs).filter(v => isLink(v, graph) && String(v[0]) === id).map(v => v[1])))]
  if (!used.length) throw new Error('此节点没有需要透传的输出，使用停用控制')
  const inputs = Object.entries(node.inputs).filter(([, v]) => isLink(v, graph))
  const result = {}
  for (const slot of used) {
    const type = outputs?.[slot]
    const match = inputs.find(([name]) => {
      const t = definition[name]?.[0] || canvas.nodes?.[id]?.inputs?.find(p => p.name === name)?.type
      return type && (type === '*' || t === '*' || t === type)
    })
    result[slot] = match ? match[1] : null
  }
  return result
}
export function indexOutputSlots(graph) {
  const slots = new Map()
  for (const node of Object.values(graph)) for (const link of Object.values(node.inputs)) {
    if (!isLink(link, graph)) continue
    const id = String(link[0])
    if (!slots.has(id)) slots.set(id, new Set())
    slots.get(id).add(link[1])
  }
  return slots
}

function traceGraph(input, runtime, catalog, canvas, switchValue, includeNodes, outputSlots) {
  const graph = {}, visited = new Set(), visiting = new Set(), controls = new Set(), bypass = new Map()
  const modes = runtime.nodeModes || {}
  const roots = runtime.outputs || []
  let blocked
  const label = node => node._meta?.title || node.class_type

  // Returns the real [source, slot], or null when muted / un-passable: the link is then dropped.
  function resolve(link, chain = new Set()) {
    const [source, slot] = link, id = String(source), node = input[id]
    if (!node) throw new Error('连接源节点不存在：' + id)
    if (chain.has(id)) throw new Error('旁路或开关形成了循环连接')
    if (modes[id] === 'muted') { controls.add(id); blocked = id; return null }
    if (modes[id] === 'bypass') {
      controls.add(id)
      if (!bypass.has(id)) bypass.set(id, bypassLinks(input, id, catalog, canvas, outputSlots))
      const next = bypass.get(id)[slot]
      if (!next) { blocked = id; return null }
      return resolve(next, new Set(chain).add(id))
    }
    if (node.class_type === 'ComfySwitchNode' && slot === 0) {
      const enabled = switchValue(id, node)
      if (typeof enabled === 'boolean') {
        controls.add(id)
        const chosen = node.inputs[enabled ? 'on_true' : 'on_false']
        if (isLink(chosen, input)) return resolve(chosen, new Set(chain).add(id))
      }
    }
    trace(id)
    return [source, slot]
  }

  function trace(id) {
    if (visited.has(id)) return
    if (visiting.has(id)) throw new Error('工作流包含循环连接')
    if (!input[id]) throw new Error('输出节点不存在')
    if (modes[id] === 'muted') return
    if (modes[id] === 'bypass') throw new Error('输出节点不能透传，请使用停用')
    visiting.add(id)
    const node = input[id]
    const inputs = includeNodes ? { ...node.inputs } : null
    for (const [name, value] of Object.entries(node.inputs)) {
      if (!isLink(value, input)) continue
      const resolved = resolve(value)
      if (!resolved) {
        if (catalog[node.class_type]?.input?.required?.[name]) {
          const source = input[blocked], state = modes[blocked] === 'muted' ? '停用' : '旁路'
          throw new Error('当前执行路径依赖已' + state + '的节点「' + label(source) + '」：「' + label(node) + '」的必填输入「' + name + '」没有可替代的来源，请启用该节点')
        }
        if (inputs) delete inputs[name]
        continue
      }
      if (inputs) inputs[name] = resolved
    }
    if (includeNodes) graph[id] = { ...node, inputs }
    visited.add(id)
    visiting.delete(id)
  }

  roots.forEach(id => trace(String(id)))
  if (!visited.size) throw new Error('请在运行页面启用至少一个输出模块')
  return { graph, visible: new Set([...visited, ...controls]) }
}

export function compileGraph(graph, fields, values = {}, runtime = {}, catalog = {}, canvas = {}, uploaded = {}) {
  const input = materializeGraph(graph, fields, values, uploaded)
  return traceGraph(input, runtime, catalog, canvas, (_id, node) => node.inputs.switch, true, indexOutputSlots(input))
}

export function projectGraph(graph, switchFields, values, runtime, catalog, canvas, outputSlots) {
  return traceGraph(graph, runtime, catalog, canvas, (id, node) => {
    const field = switchFields.get(id)
    return field ? values[field.id] ?? field.default : node.inputs.switch
  }, false, outputSlots).visible
}
const SAVE_OUTPUT = /^(SaveImage|SaveVideo|SaveAudio|VHS_VideoCombine)$/
const PREVIEW_OUTPUT = /^(PreviewImage|PreviewAny|PreviewVideo|PreviewAudio)$/
const PLAIN_TYPES = new Set(['INT', 'FLOAT', 'STRING', 'BOOLEAN', 'COMBO'])
// An output node counts only when its connection ports are wired; an orphan SaveImage cannot run.
function wiredOutput(graph, node, schema) {
  const required = Object.entries(schema?.input?.required || {}).filter(([, d]) => typeof d?.[0] === 'string' && !PLAIN_TYPES.has(d[0]))
  if (required.length) return required.every(([name]) => isLink(node.inputs[name], graph))
  return Object.values(node.inputs).some(v => isLink(v, graph))
}
export function runtimeOutputs(graph, catalog = {}, canvas = {}) {
  const found = Object.entries(graph).flatMap(([id, node]) => {
    const preview = PREVIEW_OUTPUT.test(node.class_type)
    if (!preview && !(catalog[node.class_type]?.output_node || SAVE_OUTPUT.test(node.class_type))) return []
    if (!wiredOutput(graph, node, catalog[node.class_type])) return []
    const group = canvas.groups?.filter(g => g.nodes.includes(id)).sort((a, b) => a.nodes.length - b.nodes.length)[0]
    return [{ id, kind: preview ? 'preview' : 'save', label: group?.title || node._meta?.title || node.class_type }]
  }).sort((a, b) => (a.kind === b.kind ? 0 : a.kind === 'save' ? -1 : 1) || Number(a.id) - Number(b.id) || String(a.id).localeCompare(b.id))
  const seen = new Map()
  for (const item of found) seen.set(item.label, (seen.get(item.label) || 0) + 1)
  // Equal labels (two "保存图像") would be indistinguishable on the run page.
  return found.map(item => seen.get(item.label) > 1 ? { ...item, label: item.label + ' · 节点 ' + item.id } : item)
}
// Saved outputs run by default; previews only when the workflow has nothing to save.
export function defaultOutputs(modules) {
  const saved = modules.filter(item => item.kind === 'save')
  return (saved.length ? saved : modules).map(item => item.id)
}

// Run up to one node: wire a temporary preview onto its first image / mask output.
export function previewTarget(graph, id, catalog = {}, canvas = {}) {
  const node = graph[id]
  if (!node) throw new Error('这个节点没有对应的 API 节点，无法单独运行')
  if (PREVIEW_OUTPUT.test(node.class_type) || SAVE_OUTPUT.test(node.class_type) || catalog[node.class_type]?.output_node) {
    return { graph, outputId: String(id) }
  }
  const types = catalog[node.class_type]?.output || canvas.nodes?.[id]?.outputs?.map(p => p.type) || []
  const slot = types.findIndex(type => type === 'IMAGE' || type === 'MASK')
  if (slot < 0) throw new Error('「' + (node._meta?.title || node.class_type) + '」没有图像或遮罩输出，暂不能单独预览')
  const result = copy(graph)
  let next = Math.max(0, ...Object.keys(result).map(Number).filter(Number.isSafeInteger)) + 1
  const create = (class_type, inputs) => { while (result[String(next)]) next++; const key = String(next++); result[key] = { class_type, inputs, _meta: { title: '临时预览' } }; return key }
  const source = types[slot] === 'MASK' ? [create('MaskToImage', { mask: [String(id), slot] }), 0] : [String(id), slot]
  return { graph: result, outputId: create('PreviewImage', { images: source }) }
}
export function assembleGraphUI(graph, server = {}, previous = [], canvas = {}) {
  const catalog = nodeCatalog(graph, server), result = assembleWorkflow(graph, catalog), old = new Map(previous.map(f => [f.id, f]))
  for (const [id, node] of Object.entries(graph)) {
    const schema = catalog[node.class_type], definition = defs(schema)
    for (const [name, value] of Object.entries(node.inputs)) if (value && !Array.isArray(value) && typeof value === 'object' && !/Widget$/.test(value.type || '') && name !== 'rgthree_comparer') {
      const visit = (object, path = []) => {
        if (path.length > 2) return
        for (const [key, leaf] of Object.entries(object)) {
          if (['__proto__', 'constructor', 'prototype'].includes(key)) continue
          const route = [...path, key]
          if (leaf && !Array.isArray(leaf) && typeof leaf === 'object') { visit(leaf, route); continue }
          if (!['string', 'number', 'boolean'].includes(typeof leaf)) continue
          let kind = typeof leaf === 'boolean' ? 'toggle' : typeof leaf === 'number' ? 'number' : 'text', options
          if (/lora|model|ckpt/i.test(key)) {
            options = [...new Set(Object.values(graph).filter(n => n.class_type === node.class_type).flatMap(n => Object.values(n.inputs)).filter(v => v && typeof v === 'object' && typeof v[key] === 'string').map(v => v[key]))]
            if (options.length) kind = 'select'
          }
          result.fields.push({ id: id + '::' + name + '::' + JSON.stringify(route), nodeId: id, name, path: route, label: [name, ...route].join(' / '), nodeTitle: node._meta?.title || node.class_type, default: leaf, valueType: typeof leaf, kind, options, enabled: true, advanced: true, optionSource: options ? '工作流结构化参数中已有值' : undefined, step: Number.isInteger(leaf) ? 1 : 0.01 })
        }
      }
      visit(value)
    }
    const imagePorts = Object.entries(definition).filter(([, d]) => d?.[0] === 'IMAGE').sort(([a], [b]) => a.localeCompare(b, undefined, { numeric: true }))
    function mediaSources(source, seen = new Set()) {
      if (seen.has(source) || !graph[source]) return []
      seen.add(source)
      const direct = result.fields.filter(f => f.nodeId === source && f.kind === 'image' && !f.virtualImage)
      if (direct.length) return direct
      return Object.values(graph[source].inputs).filter(v => isLink(v, graph)).flatMap(v => mediaSources(String(v[0]), seen))
    }
    if (imagePorts.length > 1) for (const [name] of imagePorts) if (isLink(node.inputs[name], graph)) {
      const sources = [...new Map(mediaSources(String(node.inputs[name][0])).map(f => [f.id, f])).values()]
      if (sources.length === 1 && !sources[0].mediaGroup) sources[0].mediaGroup = id
    }
    for (const [name] of imagePorts) {
      if (node.inputs[name] !== undefined && node.inputs[name] !== null) continue
      result.fields.push({ id: id + '::' + name, nodeId: id, name, label: name, nodeTitle: node._meta?.title || node.class_type, kind: 'image', default: '', enabled: true, advanced: false, virtualImage: true, optional: !schema.input.required?.[name], mediaGroup: imagePorts.length > 1 ? id : undefined })
    }
    for (const [name, type] of Object.entries(definition)) if (type?.[0] === 'MASK' && !isLink(node.inputs[name], graph)) {
      const firstImage = imagePorts.find(([key]) => isLink(node.inputs[key], graph))
      // A transformed intermediate image may have different geometry. Do not paint
      // on an upstream original and silently assume its mask coordinates still match.
      const source = firstImage ? result.fields.find(f => f.nodeId === String(node.inputs[firstImage[0]][0]) && f.kind === 'image' && !f.virtualImage) : null
      const reference = source?.id || (!firstImage && imagePorts[0] ? id + '::' + imagePorts[0][0] : undefined)
      result.fields.push({ id: id + '::' + name, nodeId: id, name, label: '遮罩 · ' + name, nodeTitle: node._meta?.title || node.class_type, kind: 'image', default: '', enabled: true, advanced: !reference, virtualMask: true, maskReference: reference, maskWarning: reference ? undefined : '参考图来自中间处理节点，请上传与该端口对应尺寸和坐标的遮罩；不会对上游原图猜测位置。', optional: !schema.input.required?.[name] })
    }
    for (const field of result.fields.filter(f => f.nodeId === id)) {
      const optionSource = definition[field.name]?.[1]?.optionSource
      if (optionSource) field.optionSource = optionSource
      if (field.kind === 'image' && !field.virtualImage) {
        const slot = schema?.output?.indexOf('MASK')
        if (slot >= 0 && Object.values(graph).some(n => Object.values(n.inputs).some(v => isLink(v, graph) && String(v[0]) === id && v[1] === slot))) field.maskSlot = slot
      }
      if (field.name === 'switch' && field.kind === 'toggle') { field.advanced = false; field.label = node._meta?.title || '路径开关' }
    }
  }
  result.fields = result.fields.map(field => {
    const saved = old.get(field.id)
    return saved ? { ...field, label: saved.customLabel ? saved.label : field.label, enabled: saved.enabled ?? field.enabled, advanced: saved.advanced, kind: saved.customKind ? saved.kind : field.kind, customKind: saved.customKind, customLabel: saved.customLabel, customAdvanced: saved.customAdvanced } : field
  })
  return { ...result, catalog }
}
export function materializeMedia(graph, fields, values, uploaded) {
  const result = copy(graph), ids = new Set(Object.keys(result)); let next = Math.max(0, ...Object.keys(result).map(Number).filter(n => Number.isSafeInteger(n) && n >= 0 && n <= 1000000000)) + 1
  const create = (type, inputs) => { while (ids.has(String(next))) next++; const id = String(next++); ids.add(id); result[id] = { class_type: type, inputs }; return id }
  for (const field of fields) {
    if (field.enabled === false) continue
    if (field.virtualImage) {
      const filename = uploaded[field.id] || values[field.id]
      if (filename && typeof filename !== 'string') throw new Error('图像端口需要有效的服务端文件名')
      if (filename && result[field.nodeId]) result[field.nodeId].inputs[field.name] = [create('LoadImage', { image: filename }), 0]
    }
    if (field.virtualMask) {
      const filename = uploaded[field.id] || values[field.id]
      if (filename && result[field.nodeId]) result[field.nodeId].inputs[field.name] = [create('LoadImageMask', { image: filename, channel: 'red' }), 0]
    }
    const mask = uploaded[field.id + '::$mask'] || values[field.id + '::$mask']
    if (mask && field.maskSlot !== undefined) {
      const loader = create('LoadImageMask', { image: mask, channel: 'red' })
      for (const node of Object.values(result)) for (const [name, value] of Object.entries(node.inputs)) if (isLink(value, result) && String(value[0]) === field.nodeId && value[1] === field.maskSlot) node.inputs[name] = [loader, 0]
    }
  }
  return result
}
