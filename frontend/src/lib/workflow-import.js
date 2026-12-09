import { parseWorkflow } from './workflow.js'
import { canvasMatchError, compatibleCanvas, normalizedWorkflowName, parseCanvasMetadata, readCanvasWorkflow, workflowDisplayName } from './workflow-canvas.js'

const maxFileBytes = 4 * 1024 * 1024

export const workflowFileKinds = { api: 'API 工作流', canvas: '画布工作流' }

export async function readWorkflowFile(file, expectedKind) {
  if (file.size > maxFileBytes) throw new Error('工作流 JSON 超过 4 MB')
  let raw
  try { raw = JSON.parse(await file.text()) }
  catch { throw new Error('无法读取有效的工作流 JSON') }
  const kind = readCanvasWorkflow(raw) ? 'canvas' : 'api'
  if (expectedKind && kind !== expectedKind) {
    throw new Error('请选择「' + workflowFileKinds[kind] + '」入口导入此文件')
  }
  return {
    fileName: file.name,
    name: file.name.replace(/\.json$/i, ''),
    kind,
    data: kind === 'canvas' ? parseCanvasMetadata(raw) : parseWorkflow(raw),
  }
}

export async function readWorkflowBatch(files, kind) {
  const entries = [], errors = []
  for (const file of files) {
    try { entries.push(await readWorkflowFile(file, kind)) }
    catch (error) { errors.push({ fileName: file.name, message: error.message }) }
  }
  return { entries, errors }
}

export function planWorkflowBatch(entries, workflows, overwrite) {
  const byName = new Map()
  for (const entry of entries) {
    const key = normalizedWorkflowName(entry.name)
    const group = byName.get(key) || []
    group.push(entry)
    byName.set(key, group)
  }

  const saved = new Map()
  for (const workflow of workflows) {
    if (workflow.provider !== 'comfy') continue
    const key = normalizedWorkflowName(workflow.name)
    const matches = saved.get(key) || []
    matches.push(workflow)
    saved.set(key, matches)
  }
  return [...byName].map(([key, group]) => {
    const name = workflowDisplayName(group[0].name) || group[0].name
    const matches = saved.get(key) || []
    const row = { key, name, files: group.map(entry => entry.fileName), existing: matches[0] }
    if (!key) return { ...row, issue: '文件名缺少工作流名称' }
    if (matches.length > 1) return { ...row, issue: '已有多个同名条目，请从对应条目编辑' }
    const api = group.filter(entry => entry.kind === 'api')
    const canvas = group.filter(entry => entry.kind === 'canvas')
    if (api.length > 1 || canvas.length > 1) {
      return { ...row, issue: '同名文件的类型重复，请为每个工作流保留各一份 API 和画布' }
    }
    const existing = row.existing
    const graph = overwrite || !existing?.graph ? api[0]?.data : undefined
    const layout = overwrite || !existing?.canvas ? canvas[0]?.data : undefined
    const finalGraph = graph || existing?.graph
    const finalCanvas = layout || existing?.canvas
    if (finalGraph && finalCanvas && !compatibleCanvas(finalGraph, finalCanvas)) {
      return { ...row, issue: canvasMatchError(finalGraph, finalCanvas) }
    }
    if (!graph && !layout) return { ...row, issue: '同名版本已存在，已保留原文件' }
    return {
      ...row, name: existing?.name || name, graph, canvas: layout,
      hasApi: Boolean(finalGraph), hasCanvas: Boolean(finalCanvas),
      replaces: Boolean((graph && existing?.graph) || (layout && existing?.canvas)),
    }
  })
}
