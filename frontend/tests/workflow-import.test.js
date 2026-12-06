import test from 'node:test'
import assert from 'node:assert/strict'
import { planWorkflowBatch, readWorkflowBatch, readWorkflowFile } from '../src/lib/workflow-import.js'

const file = (name, raw) => new File([JSON.stringify(raw)], name)
const api = (text = 'first') => ({ '1': { class_type: 'PrimitiveStringMultiline', inputs: { value: text } } })
const drawing = (type = 'PrimitiveStringMultiline') => ({ nodes: [{ id: 1, type, pos: [105, 42] }] })

test('parses separate batches and reports malformed or misplaced files without dropping good files', async () => {
  const { entries, errors } = await readWorkflowBatch([
    file('高分辨率_API.json', { prompt: api() }),
    file('高分辨率_画布.json', drawing()),
    new File(['{'], '破损.json'),
  ], 'api')
  assert.deepEqual(entries.map(entry => entry.name), ['高分辨率_API'])
  assert.match(errors[0].message, /画布工作流/)
  assert.match(errors[1].message, /有效的工作流 JSON/)
})

test('combines a same-name graph and canvas on one card and keeps independent files', async () => {
  const files = await Promise.all([
    readWorkflowFile(file('高分辨率 (API Format).json', api())),
    readWorkflowFile(file('高分辨率_画布.json', { workflow: drawing() })),
    readWorkflowFile(file('另一份_API.json', api())),
  ])
  const plan = planWorkflowBatch(files, [], false)
  assert.deepEqual(plan.map(row => [row.name, row.hasApi, row.hasCanvas]), [
    ['高分辨率', true, true], ['另一份', true, false],
  ])
  assert.deepEqual(plan[0].canvas.nodes['1'].pos, [105, 42])
})

test('fills a missing version and requires opt-in to replace an existing version', async () => {
  const original = { id: 'current-id', name: '高分辨率', provider: 'comfy', graph: api() }
  const entries = await Promise.all([
    readWorkflowFile(file('高分辨率_API.json', api('revised'))),
    readWorkflowFile(file('高分辨率.json', drawing())),
  ])
  const [keep] = planWorkflowBatch(entries, [original], false)
  assert.equal(keep.existing, original)
  assert.equal(keep.graph, undefined)
  assert.equal(keep.hasApi && keep.hasCanvas, true)
  const [replace] = planWorkflowBatch(entries, [original], true)
  assert.equal(replace.existing.id, 'current-id')
  assert.equal(replace.replaces, true)
  assert.equal(replace.graph['1'].inputs.value, 'revised')
})

test('keeps incompatible files, duplicate types, and ambiguous existing names from being overwritten', async () => {
  const graph = await readWorkflowFile(file('构图_API.json', api()))
  const canvas = await readWorkflowFile(file('构图_画布.json', drawing('KSampler')))
  assert.match(planWorkflowBatch([graph, canvas], [], true)[0].issue, /节点不匹配/)
  assert.match(planWorkflowBatch([graph, graph], [], true)[0].issue, /类型重复/)
  const existing = [{ id: 'one', name: '构图', provider: 'comfy' }, { id: 'two', name: '构图_API', provider: 'comfy' }]
  assert.match(planWorkflowBatch([graph], existing, true)[0].issue, /多个同名条目/)
})
