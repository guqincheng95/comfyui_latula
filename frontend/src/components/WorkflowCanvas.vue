<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'

const props = defineProps({
  scene: { type: Object, required: true }, prefix: String, positions: { type: Object, default: () => ({}) },
  modes: { type: Object, default: () => ({}) }, execution: Object, fullscreen: Boolean, dialogOpen: Boolean,
})
const emit = defineEmits(['edit', 'move', 'fullscreen', 'run-node'])
const viewport = ref(null), drag = ref(null), selectedId = ref(null)
let lastTap = { id: null, time: 0 }
const view = reactive({ x: 0, y: 0, zoom: 1 })
const pointers = new Map()
let gesture, observer
const nodes = computed(() => props.scene.nodes.map(node => {
  const position = drag.value?.id === node.id ? drag.value : props.positions[node.id]
  return position ? { ...node, x: position.x, y: position.y } : node
}))
const edges = computed(() => {
  const byId = new Map(nodes.value.map(node => [node.id, node]))
  return props.scene.links.flatMap((link, index) => {
    const from = byId.get(link.from), to = byId.get(link.to)
    if (!from || !to) return []
    const x1 = from.x + from.w, x2 = to.x
    const y1 = from.y + 49 + 17 * Math.min(link.out, Math.max(0, from.outputs.length - 1))
    const y2 = to.y + 49 + 17 * Math.min(link.in, Math.max(0, to.inputs.length - 1))
    const curve = Math.max(38, Math.min(300, Math.abs(x2 - x1) * 0.5))
    return [{ ...link, key: link.id + ':' + index, d: `M ${x1} ${y1} C ${x1 + curve} ${y1}, ${x2 - curve} ${y2}, ${x2} ${y2}` }]
  })
})
const selected = computed(() => nodes.value.find(node => node.id === selectedId.value) || null)
const modeFor = node => node.execId ? props.modes[node.execId] || 'enabled'
  : ({ 2: 'muted', 4: 'bypass' })[node.mode] || 'enabled'
const isRunning = node => Boolean(props.execution?.node && (node.execId === props.execution.node
  || (node.subgraph && props.execution.node.startsWith((props.prefix || '') + node.id + ':'))))
const wireColor = kind => ({ IMAGE: '#77c5ef', MASK: '#8fe1be', MODEL: '#f4bd6a', CONDITIONING: '#cfaae7', LATENT: '#e38fb5' })[kind] || '#8c9cbb'
const limit = zoom => Math.max(0.018, Math.min(2.8, zoom))

function fit() {
  if (!viewport.value || !nodes.value.length) return
  const { clientWidth: w, clientHeight: h } = viewport.value
  if (!w || !h) return
  const boxes = [...nodes.value.map(node => [node.x, node.y, node.w, node.h]), ...props.scene.groups.map(group => group.bounds)]
  const x = Math.min(...boxes.map(box => box[0])), y = Math.min(...boxes.map(box => box[1]))
  const width = Math.max(...boxes.map(box => box[0] + box[2])) - x
  const height = Math.max(...boxes.map(box => box[1] + box[3])) - y
  view.zoom = Math.min(1.05, limit(Math.min((w - 34) / width, (h - 36) / height)))
  view.x = (w - width * view.zoom) / 2 - x * view.zoom
  view.y = (h - height * view.zoom) / 2 - y * view.zoom
}
function point(event) {
  const rect = viewport.value.getBoundingClientRect()
  return { x: event.clientX - rect.left, y: event.clientY - rect.top }
}
function zoomAt(factor, center = { x: viewport.value.clientWidth / 2, y: viewport.value.clientHeight / 2 }) {
  const zoom = limit(view.zoom * factor), scale = zoom / view.zoom
  view.x = center.x - (center.x - view.x) * scale
  view.y = center.y - (center.y - view.y) * scale
  view.zoom = zoom
}
function pinch() {
  const [a, b] = [...pointers.values()]
  return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, distance: Math.hypot(a.x - b.x, a.y - b.y) }
}
function start(event) {
  if (event.button !== 0 || pointers.size >= 2) return
  const id = event.target.closest('[data-canvas-node]')?.dataset.canvasNode
  const origin = point(event)
  pointers.set(event.pointerId, origin)
  viewport.value.setPointerCapture(event.pointerId)
  if (pointers.size === 2) {
    if (drag.value) emit('move', drag.value)
    drag.value = null
    gesture = { kind: 'pinch', ...pinch(), zoom: view.zoom, panX: view.x, panY: view.y }
  } else {
    const node = nodes.value.find(item => item.id === id)
    // Touch safety: only an already selected node can be dragged; any other drag moves the canvas.
    gesture = { kind: node && node.id === selectedId.value ? 'node' : 'pan', node, origin, panX: view.x, panY: view.y, moved: false }
  }
}
function move(event) {
  if (!pointers.has(event.pointerId)) return
  const current = point(event)
  pointers.set(event.pointerId, current)
  if (gesture?.kind === 'pinch' && pointers.size === 2) {
    const target = pinch()
    const scale = limit(gesture.zoom * target.distance / Math.max(1, gesture.distance)) / gesture.zoom
    view.zoom = gesture.zoom * scale
    view.x = target.x - (gesture.x - gesture.panX) * scale
    view.y = target.y - (gesture.y - gesture.panY) * scale
  } else if (gesture && gesture.kind !== 'pinch') {
    const dx = current.x - gesture.origin.x, dy = current.y - gesture.origin.y
    if (!gesture.moved && Math.hypot(dx, dy) < 5) return
    gesture.moved = true
    if (gesture.kind === 'node') {
      drag.value = { id: gesture.node.id, x: gesture.node.x + dx / view.zoom, y: gesture.node.y + dy / view.zoom }
    } else {
      view.x = gesture.panX + dx
      view.y = gesture.panY + dy
    }
  }
}
function tapNode(node) {
  const now = performance.now()
  selectedId.value = node.id
  // Two quick taps on the same node open its editor.
  if (lastTap.id === node.id && now - lastTap.time < 360) { lastTap = { id: null, time: 0 }; emit('edit', node); return }
  lastTap = { id: node.id, time: now }
}
function finish(event) {
  if (!pointers.delete(event.pointerId)) return
  if (gesture && gesture.kind !== 'pinch' && event.type === 'pointerup') {
    if (gesture.kind === 'node' && drag.value) emit('move', drag.value)
    else if (!gesture.moved) { if (gesture.node) tapNode(gesture.node); else selectedId.value = null }
  }
  if (!pointers.size) {
    drag.value = null
    gesture = null
  }
}
onMounted(() => {
  observer = new ResizeObserver(fit)
  observer.observe(viewport.value)
  fit()
})
onBeforeUnmount(() => observer?.disconnect())
watch(() => props.scene, () => { if (!props.scene.nodes.some(node => node.id === selectedId.value)) selectedId.value = null; fit() }, { flush: 'post' })
</script>

<template>
  <section class="workflow-canvas" :class="{ 'canvas-fullscreen': fullscreen }" :inert="dialogOpen"
    aria-label="工作流画布" @keydown.esc="fullscreen && emit('fullscreen', false)">
    <div class="canvas-tools" role="toolbar" aria-label="画布工具栏">
      <button v-if="fullscreen" class="canvas-view-toggle" type="button" @click="emit('fullscreen', false)">返回画布</button>
      <span class="canvas-count">{{ nodes.length }} 个节点 · {{ edges.length }} 条连线</span>
      <div class="canvas-shortcuts">
        <button v-if="!fullscreen" class="canvas-view-toggle" type="button" @click="emit('fullscreen', true)">进入全屏</button>
        <button type="button" @click="fit">全图定位</button>
        <button type="button" aria-label="缩小画布" @click="zoomAt(0.75)">−</button>
        <button type="button" aria-label="放大画布" @click="zoomAt(1.33)">+</button>
        <slot name="actions" />
      </div>
    </div>
    <slot name="panel" />
    <div ref="viewport" class="canvas-viewport"
      @pointerdown="start" @pointermove="move" @pointerup="finish" @pointercancel="finish" @lostpointercapture="finish"
      @wheel.prevent="zoomAt(Math.exp(-$event.deltaY * 0.0015), point($event))">
      <div class="canvas-world" :style="{ transform: `translate(${view.x}px,${view.y}px) scale(${view.zoom})` }">
        <div v-for="group in scene.groups" :key="group.id" class="canvas-group"
          :style="{ left: group.bounds[0] + 'px', top: group.bounds[1] + 'px', width: group.bounds[2] + 'px', height: group.bounds[3] + 'px' }">
          <strong>{{ group.title }}</strong>
        </div>
        <svg class="canvas-wires" width="1" height="1" aria-hidden="true">
          <path v-for="edge in edges" :key="edge.key" :d="edge.d" :stroke="wireColor(edge.type)" />
        </svg>
        <button v-for="node in nodes" :key="node.id" :data-canvas-node="node.id" type="button"
          class="canvas-node" :class="[modeFor(node), { 'is-running': isRunning(node), 'is-note': !!node.note, 'is-selected': node.id === selectedId }]"
          :style="{ left: node.x + 'px', top: node.y + 'px', width: node.w + 'px', height: node.h + 'px' }"
          @click="!$event.detail && emit('edit', node)">
          <span class="canvas-node-title">{{ node.title }}</span>
          <span v-if="isRunning(node)" class="node-running-text">
            {{ execution.total ? execution.step + ' / ' + execution.total + ' 步' : '执行中' }}
          </span>
          <span v-else-if="modeFor(node) !== 'enabled'" class="node-state-text">{{ modeFor(node) === 'bypass' ? '旁路' : '停用' }}</span>
          <span v-if="node.note" class="canvas-note">{{ node.note }}</span>
          <span v-else class="canvas-ports">
            <span><span v-for="(port, index) in node.inputs" :key="index" class="in-port" :style="{ '--socket': wireColor(port.type) }">{{ port.name || port.type || '输入' }}</span></span>
            <span><span v-for="(port, index) in node.outputs" :key="index" class="out-port" :style="{ '--socket': wireColor(port.type) }">{{ port.name || port.type || '输出' }}</span></span>
          </span>
        </button>
      </div>
    </div>
    <div v-if="selected" class="canvas-selection" role="toolbar" aria-label="已选节点">
      <span class="canvas-selection-title">{{ selected.title }}</span>
      <button type="button" @click="emit('edit', selected)">编辑</button>
      <button v-if="selected.execId" type="button" @click="emit('run-node', selected)">运行到此</button>
      <button type="button" aria-label="取消选择" @click="selectedId = null">✕</button>
    </div>
  </section>
</template>

<style scoped>
.workflow-canvas { position: relative; border: 1px solid #816643; border-radius: 5px; overflow: hidden; background: #111923; }
.canvas-tools {
  position: relative; z-index: 1; display: flex; align-items: stretch; gap: 8px;
  padding: 6px 9px 0; color: #d3c0a2; font-size: 12px; background: #171f2c; border-bottom: 1px solid #655742;
}
.canvas-count { align-self: center; white-space: nowrap; margin-right: auto; }
.canvas-shortcuts { min-width: 0; display: flex; align-items: flex-end; gap: 4px; overflow-x: auto; scrollbar-width: thin; }
.canvas-tools button, .canvas-tools :slotted(button) {
  flex: none; min-height: 42px; min-width: 34px; padding: 4px 9px; border: 1px solid #615441;
  border-radius: 5px 5px 0 0; background: #26272f; color: #f1d8a0; font-size: 12px; white-space: nowrap;
}
.canvas-tools .canvas-view-toggle { align-self: flex-end; background: #403529; border-color: #9b784b; }
.canvas-tools :slotted(.canvas-submit) { background: #b48748; color: #151920; }
.canvas-viewport { position: relative; height: clamp(360px, 63dvh, 720px); overflow: hidden; touch-action: none; user-select: none; background: #0d151f; cursor: grab; }
.workflow-canvas.canvas-fullscreen {
  position: fixed; z-index: 28; inset: 0; display: flex; flex-direction: column;
  height: 100dvh; border: 0; border-radius: 0; background: #0d151f;
}
.canvas-fullscreen .canvas-tools {
  padding: calc(6px + env(safe-area-inset-top)) max(10px, env(safe-area-inset-right)) 0 max(10px, env(safe-area-inset-left));
}
.canvas-fullscreen .canvas-viewport { flex: 1; min-height: 0; height: auto; }
@media (max-width: 600px) { .canvas-count { display: none; } }
.canvas-viewport:active { cursor: grabbing; }
.canvas-world { position: absolute; inset: 0 auto auto 0; transform-origin: 0 0; width: 1px; height: 1px; }
.canvas-wires { position: absolute; inset: 0 auto auto 0; overflow: visible; fill: none; stroke-width: 3; pointer-events: none; opacity: 0.88; }
.canvas-group { position: absolute; border: 2px solid #b1a48962; background: #635d5230; border-radius: 8px; pointer-events: none; }
.canvas-group strong { display: block; padding: 8px 13px; font-size: 22px; color: #f3d8a2; }
.canvas-node { position: absolute; padding: 0; display: block; text-align: left; background: #1d2836; border: 2px solid #677891; border-radius: 8px; color: #e7d8c0; cursor: inherit; box-shadow: 0 5px 12px #0007; }
.canvas-node-title { display: block; position: absolute; inset: 0 0 auto; padding: 8px; height: 36px; font-size: 16px; line-height: 20px; text-overflow: ellipsis; white-space: nowrap; overflow: hidden; border-radius: 6px 6px 0 0; background: #303747; color: #ffdfaa; }
.canvas-ports { position: absolute; display: grid; grid-template-columns: repeat(2, minmax(0,1fr)); inset: 38px 0 0; }
.canvas-ports > span { min-width: 0; }
.in-port, .out-port { position: relative; display: block; height: 17px; line-height: 17px; padding-inline: 9px; font-size: 11px; text-overflow: ellipsis; white-space: nowrap; }
.out-port { text-align: right; }
.in-port::before, .out-port::after { position: absolute; content: ''; width: 8px; height: 8px; top: 5px; border-radius: 50%; background: var(--socket); }
.in-port::before { left: -5px; }
.out-port::after { right: -5px; }
.node-state-text, .node-running-text { position: absolute; top: -24px; left: 4px; color: #e7d0f3; font-size: 14px; font-weight: 700; background: #1c1627; padding: 2px 6px; border-radius: 3px; }
.canvas-node.bypass { border-style: dashed; opacity: 0.72; }
.canvas-node.muted { opacity: 0.57; }
.canvas-node.is-running { border-color: #99e8ab; box-shadow: 0 0 14px #8ce39c, 0 0 2px 2px #8ce39c; }
.node-running-text { color: #b7ffca; }
.canvas-node.is-note { background: #403324; border-color: #a6864d; }
.canvas-node.is-selected { border-color: #ffd37a; box-shadow: 0 0 0 3px #ffd37a66, 0 5px 12px #0007; }
.canvas-selection {
  position: absolute; z-index: 2; left: 50%; bottom: calc(10px + env(safe-area-inset-bottom)); transform: translateX(-50%);
  display: flex; align-items: center; gap: 6px; max-width: calc(100% - 20px); padding: 6px 8px;
  background: #171f2cf2; border: 1px solid #b48748; border-radius: 8px; box-shadow: 0 4px 14px #000a;
}
.canvas-selection-title { min-width: 0; max-width: 40vw; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: #ffdfaa; font-size: 13px; }
.canvas-selection button { flex: none; min-height: 40px; min-width: 40px; padding: 4px 11px; border: 1px solid #9b784b; border-radius: 6px; background: #403529; color: #f1d8a0; font-size: 13px; }
.canvas-note { display: -webkit-box; position: absolute; top: 44px; left: 10px; right: 10px; -webkit-line-clamp: 4; -webkit-box-orient: vertical; overflow: hidden; font-size: 13px; }
</style>
