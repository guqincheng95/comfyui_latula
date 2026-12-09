import test from 'node:test'
import assert from 'node:assert/strict'
import { assembleGraphUI, compileGraph, bypassLinks, defaultOutputs, nodeCatalog, previewTarget, runtimeOutputs, projectGraph, indexOutputSlots } from '../src/lib/graph-ui.js'
import { CANVAS_MATCH_MIN, canvasMatchError, canvasNodeStates, compareCanvasToApi, compatibleCanvas, parseCanvasMetadata } from '../src/lib/workflow-canvas.js'
import { defaults } from '../src/lib/workflow.js'

// A reduced copy of the shape that broke in practice: optional text sources feeding a concatenation,
// a sampler chain, one saved image, previews (one off the main path) and an orphan SaveImage.
const server = {
  Text: { input: { required: { text: ['STRING'] } }, output: ['STRING'] },
  Concat: { input: { required: { delimiter: ['STRING'] }, optional: { text_a: ['STRING'], text_b: ['STRING'], text_c: ['STRING'] } }, output: ['STRING'] },
  Encode: { input: { required: { text: ['STRING'] } }, output: ['CONDITIONING'] },
  Sampler: { input: { required: { positive: ['CONDITIONING'] } }, output: ['LATENT'] },
  Decode: { input: { required: { samples: ['LATENT'] } }, output: ['IMAGE'] },
  LoadImage: { input: { required: { image: ['STRING'] } }, output: ['IMAGE', 'MASK'] },
  Scale: { input: { required: { image: ['IMAGE'] } }, output: ['IMAGE', 'MASK'] },
  SaveImage: { input: { required: { images: ['IMAGE'] } }, output_node: true, output: [] },
  PreviewImage: { input: { required: { images: ['IMAGE'] } }, output_node: true, output: [] },
}
const graph = () => ({
  1: { class_type: 'Text', inputs: { text: 'fixed' } },
  2: { class_type: 'Text', inputs: { text: 'shot' } },
  3: { class_type: 'Concat', inputs: { delimiter: ',', text_a: ['1', 0], text_b: ['2', 0] } },
  4: { class_type: 'Encode', inputs: { text: ['3', 0] } },
  5: { class_type: 'Sampler', inputs: { positive: ['4', 0] } },
  6: { class_type: 'Decode', inputs: { samples: ['5', 0] } },
  7: { class_type: 'SaveImage', inputs: { images: ['6', 0] } },
  8: { class_type: 'PreviewImage', inputs: { images: ['6', 0] } },
  9: { class_type: 'LoadImage', inputs: { image: 'ref.png' } },
  10: { class_type: 'Scale', inputs: { image: ['9', 0] } },
  11: { class_type: 'PreviewImage', inputs: { images: ['10', 0] } },
  12: { class_type: 'SaveImage', inputs: {} },
})
const run = (outputs, nodeModes = {}, g = graph()) => {
  const ui = assembleGraphUI(g, server)
  return compileGraph(g, ui.fields, defaults(ui.fields), { outputs, nodeModes }, ui.catalog)
}

test('bypassing or muting an input-less prompt node drops only its link', () => {
  for (const mode of ['bypass', 'muted']) {
    const { graph: compiled } = run(['7'], { 2: mode })
    assert.equal(compiled[2], undefined)
    assert.equal(compiled[3].inputs.text_b, undefined)
    assert.deepEqual(compiled[3].inputs.text_a, ['1', 0])
    assert.ok(compiled[7])
  }
})

test('a node that has no passthrough yields no link; a required port names the blocker', () => {
  assert.deepEqual(bypassLinks(graph(), '2', nodeCatalog(graph(), server)), { 0: null })
  // Concatenation passes the first connected STRING input through.
  assert.deepEqual(bypassLinks(graph(), '3', nodeCatalog(graph(), server)), { 0: ['1', 0] })
  assert.throws(() => run(['7'], { 3: 'muted' }), /依赖已停用的节点.*必填输入「text」/)
})

test('outputs list saves and previews, hide orphans, and keep equal labels distinguishable', () => {
  const catalog = nodeCatalog(graph(), server)
  const modules = runtimeOutputs(graph(), catalog, {})
  assert.deepEqual(modules.map(m => [m.id, m.kind]), [['7', 'save'], ['8', 'preview'], ['11', 'preview']])
  assert.equal(new Set(modules.map(m => m.label)).size, 3)
  assert.deepEqual(defaultOutputs(modules), ['7'])
  assert.deepEqual(defaultOutputs(modules.filter(m => m.kind === 'preview')), ['8', '11'])
})

test('a single output pulls in only its own upstream and ignores off-axis branches', () => {
  const only7 = run(['7']).graph
  assert.equal(only7[9], undefined)
  assert.equal(only7[11], undefined)
  const only11 = run(['11']).graph
  assert.deepEqual(Object.keys(only11).sort(), ['10', '11', '9'])
  const ui = assembleGraphUI(graph(), server)
  const visible = projectGraph(graph(), new Map(), defaults(ui.fields), { outputs: ['7'] }, ui.catalog, {}, indexOutputSlots(graph()))
  assert.equal(visible.has('9'), false)
})

test('run to node wires a temporary preview onto the first image or mask output', () => {
  const g = graph(), catalog = nodeCatalog(g, server)
  const target = previewTarget(g, '10', catalog, {})
  assert.equal(g[13], undefined)
  assert.deepEqual(target.graph[target.outputId].inputs.images, ['10', 0])
  assert.equal(target.graph[target.outputId].class_type, 'PreviewImage')
  const sourceOnly = { 1: { class_type: 'MaskMaker', inputs: {} } }
  const mask = previewTarget(sourceOnly, '1', { MaskMaker: { output: ['MASK'], input: {} } }, {})
  assert.equal(mask.graph[Object.keys(mask.graph).find(id => mask.graph[id].class_type === 'MaskToImage')].inputs.mask[0], '1')
  assert.equal(previewTarget(g, '7', catalog, {}).outputId, '7')
  assert.throws(() => previewTarget(g, '3', catalog, {}), /没有图像或遮罩输出/)
  const compiled = compileGraph(target.graph, [], {}, { outputs: [target.outputId] }, catalog).graph
  assert.deepEqual(Object.keys(compiled).sort(), ['10', '13', '9'])
})

const canvasOf = (graphValue, extra = []) => parseCanvasMetadata({
  nodes: [...Object.entries(graphValue).map(([id, node]) => ({ id: Number(id), type: node.class_type, mode: 0, pos: [Number(id) * 10, 0], size: [200, 80], inputs: [], outputs: [] })), ...extra],
})
test('canvas pairing needs the API nodes to exist with the same types', () => {
  const g = graph(), canvas = canvasOf(g, [{ id: 90, type: 'MarkdownNote', widgets_values: ['note'], pos: [0, 0], size: [100, 100] }])
  assert.equal(compareCanvasToApi(g, canvas).score, 1)
  assert.equal(compatibleCanvas(g, canvas), true)
  // A different workflow that happens to reuse the same small IDs.
  const other = canvasOf(Object.fromEntries(Object.entries(g).map(([id, node]) => [id, { ...node, class_type: 'Other' + id }])))
  assert.equal(compatibleCanvas(g, other), false)
  assert.match(canvasMatchError(g, other), /节点不匹配.*80%/)
  assert.equal(CANVAS_MATCH_MIN, 0.8)
  // The canvas holds many nodes the API never had (a different file): too far apart.
  const bloated = canvasOf(g, Array.from({ length: 12 }, (_, i) => ({ id: 100 + i, type: 'KSampler', mode: 0, pos: [0, 0], size: [10, 10] })))
  assert.equal(compatibleCanvas(g, bloated), false)
})

test('canvas bypass and mute states are reported for nodes the API still contains', () => {
  const g = graph(), canvas = canvasOf(g)
  canvas.nodes[2].mode = 4
  canvas.nodes[1].mode = 2
  assert.deepEqual(canvasNodeStates(g, canvas).map(s => [s.id, s.mode]), [['1', 'muted'], ['2', 'bypass']])
  // Muted or bypassed on the canvas means the API export normally lacks the node: not counted as missing.
  const trimmed = graph(); delete trimmed[2]
  assert.equal(compatibleCanvas(trimmed, canvas), true)
})
