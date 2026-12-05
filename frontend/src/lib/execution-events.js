// The HTTP queue/history path remains the source of task lifecycle and results.
export function watchComfyExecution(workflow, clientId, update) {
  if (workflow.provider !== 'comfy' || workflow.remote || typeof WebSocket !== 'function') return () => {}
  const url = new URL(workflow.address + '/ws')
  url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:'
  url.searchParams.set('clientId', clientId)
  let socket
  try { socket = new WebSocket(url) } catch { return () => {} }
  const close = () => {
    clearTimeout(timer)
    socket.close()
    update(null)
  }
  const timer = setTimeout(close, 30 * 60 * 1000)
  let previous
  socket.addEventListener('close', () => { clearTimeout(timer); update(null) })
  socket.addEventListener('message', ({ data }) => {
    if (typeof data !== 'string') return
    let message
    try { message = JSON.parse(data) } catch { return }
    const payload = message?.data
    if (typeof payload?.prompt_id !== 'string') return
    if (message.type === 'executing' && payload.node != null) {
      previous = { promptId: payload.prompt_id, node: String(payload.display_node ?? payload.node) }
      update(previous)
    } else if (message.type === 'progress' && Number.isFinite(payload.value) && Number.isFinite(payload.max) && payload.max > 0) {
      const node = payload.node != null ? String(payload.node) : previous?.promptId === payload.prompt_id ? previous.node : null
      if (node != null) update({ promptId: payload.prompt_id, node, step: payload.value, total: payload.max })
    } else if (['execution_success', 'execution_error', 'execution_interrupted'].includes(message.type)
      || (message.type === 'executing' && payload.node === null)) {
      close()
    }
  })
  return close
}
