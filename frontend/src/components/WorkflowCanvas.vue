<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'

const props = defineProps({
  scene: { type: Object, required: true }, prefix: String, positions: { type: Object, default: () => ({}) },
  modes: { type: Object, default: () => ({}) }, execution: Object,
})
const emit = defineEmits(['select', 'move'])
const viewport = ref(null), drag = ref(null)
const view = reactive({ x: 0, y: 0, zoom: 1 })
const pointers = new Map()
let gesture, observer, measured = false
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
  measured = true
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
    gesture = { kind: node ? 'node' : 'pan', node, origin, panX: view.x, panY: view.y, moved: false }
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
    if (gesture.node) {
      drag.value = { id: gesture.node.id, x: gesture.node.x + dx / view.zoom, y: gesture.node.y + dy / view.zoom }
    } else {
      view.x = gesture.panX + dx
      view.y = gesture.panY + dy
    }
  }
}
function finish(event) {
  if (!pointers.delete(event.pointerId)) return
  if (gesture?.kind === 'node' && event.type === 'pointerup') {
    if (drag.value) emit('move', drag.value)
    else if (!gesture.moved) emit('select', gesture.node)
  }
  if (!pointers.size) {
    drag.value = null
    gesture = null
  }
}
onMounted(() => {
  observer = new ResizeObserver(() => { if (!measured) fit() })
  observer.observe(viewport.value)
  fit()
})
onBeforeUnmount(() => observer?.disconnect())
watch(() => props.scene, fit, { flush: 'post' })
</script>

<template>
  <section class="workflow-canvas" aria-label="工作流画布">
    <div class="canvas-tools">
      <span>{{ nodes.length }} 个节点 <span aria-hidden="true">·</span> {{ edges.length }} 条连线</span>
      <div>
        <button type="button" aria-label="缩小画布" @click="zoomAt(0.75)">−</button>
        <button type="button" aria-label="放大画布" @click="zoomAt(1.33)">+</button>
        <button type="button" @click="fit">全图</button>
      </div>
    </div>
    <div ref="viewport" class="canvas-viewport"
      :style="{ backgroundPosition: view.x + 'px ' + view.y + 'px', backgroundSize: Math.max(9, 28 * view.zoom) + 'px ' + Math.max(9, 28 * view.zoom) + 'px' }"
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
          class="canvas-node" :class="[modeFor(node), { 'is-running': isRunning(node), 'is-note': !!node.note }]"
          :style="{ left: node.x + 'px', top: node.y + 'px', width: node.w + 'px', height: node.h + 'px' }"
          @click="!$event.detail && emit('select', node)">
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
  </section>
</template>

<style scoped>
.workflow-canvas { border: 1px solid #816643; border-radius: 5px; overflow: hidden; background: #111923; }
.canvas-tools { display: flex; justify-content: space-between; align-items: center; gap: 6px; padding: 5px 9px; color: #d3c0a2; font-size: 12px; border-bottom: 1px solid #5b4b39; }
.canvas-tools > div { display: flex; gap: 5px; }
.canvas-tools button { min-width: 38px; min-height: 42px; padding: 3px 7px; border: 1px solid #5f513e; border-radius: 3px; background: #26242a; color: #f1d8a0; font-size: 14px; }
.canvas-viewport { position: relative; height: clamp(360px, 63dvh, 720px); overflow: hidden; touch-action: none; user-select: none; background: radial-gradient(circle, #9bb5d330 0.9px, transparent 1.2px) #0d151f; cursor: grab; }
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
.canvas-note { display: -webkit-box; position: absolute; top: 44px; left: 10px; right: 10px; -webkit-line-clamp: 4; -webkit-box-orient: vertical; overflow: hidden; font-size: 13px; }
</style>
