<script setup>
import { computed, onBeforeUnmount, ref } from 'vue'
import ModuleFields from './ModuleFields.vue'

const props = defineProps({
  group: { type: Object, required: true }, values: Object, files: Object, disabled: Boolean, advanced: Boolean,
})
const emit = defineEmits(['file', 'value', 'mask', 'clearMask', 'notice', 'mode', 'move'])
const expanded = ref(!props.advanced)
const extraOpen = ref(false)
const fieldCount = computed(() => props.group.fields.length + props.group.extraFields.length)
const movable = computed(() => !!(fieldCount.value || props.group.control))
const moveLabel = computed(() => props.advanced ? '提到常用' : '收进高级')
const fieldEvents = {
  file: (field, value) => emit('file', field, value),
  value: (field, value) => emit('value', field, value),
  mask: field => emit('mask', field),
  clearMask: field => emit('clearMask', field),
  notice: message => emit('notice', message),
}
let pressTimer, pressOrigin
function cancelPress() {
  clearTimeout(pressTimer)
  pressOrigin = undefined
}
function startPress(event) {
  if (!props.advanced || props.disabled || !movable.value || event.button !== 0 || !event.isPrimary) return
  cancelPress()
  pressOrigin = { x: event.clientX, y: event.clientY }
  pressTimer = setTimeout(move, 550)
}
function trackPress(event) {
  if (pressOrigin && Math.hypot(event.clientX - pressOrigin.x, event.clientY - pressOrigin.y) > 10) cancelPress()
}
function move() {
  cancelPress()
  if (!props.disabled) emit('move', props.group.id, props.advanced ? 'common' : 'advanced')
}
onBeforeUnmount(cancelPress)
</script>

<template>
  <article class="advanced-node" :data-node-id="group.id">
    <div class="node-card-heading">
      <button type="button" class="advanced-node-toggle" :aria-expanded="fieldCount ? expanded : undefined"
        :disabled="!movable" @click="fieldCount && (expanded = !expanded); extraOpen = false"
        @pointerdown="startPress" @pointermove="trackPress" @pointerup="cancelPress" @pointercancel="cancelPress"
        @pointerleave="cancelPress" @contextmenu="advanced && movable && $event.preventDefault()">
        <span aria-hidden="true">{{ fieldCount ? (expanded ? '▾' : '▸') : '◇' }}</span>
        <strong>{{ group.title }}</strong>
        <small v-if="group.nodeId">节点 {{ group.id }}</small>
      </button>
      <button v-if="movable" type="button" class="text-button node-move" :disabled="disabled"
        :aria-label="moveLabel + ' ' + group.title" @click="move">{{ moveLabel }}</button>
      <select v-if="group.control" class="node-mode-button" :aria-label="'节点 ' + group.id + '运行状态'"
        :value="group.control.mode" :disabled="disabled" @change="emit('mode', group.id, $event.target.value)">
        <option value="enabled">启用</option>
        <option value="bypass" :disabled="!group.control.canBypass && group.control.mode !== 'bypass'">旁路</option>
        <option value="muted">停用</option>
      </select>
    </div>
    <template v-if="expanded && fieldCount">
      <ModuleFields :fields="group.fields" :values="values" :files="files" :disabled="disabled" v-on="fieldEvents">
        <template v-if="$slots.actions" #actions="{ field }"><slot name="actions" :field="field" /></template>
      </ModuleFields>
      <details v-if="group.extraFields.length" class="node-extra" @toggle="extraOpen = $event.currentTarget.open">
        <summary>更多节点参数 · {{ group.extraFields.length }} 项</summary>
        <ModuleFields v-if="extraOpen" :fields="group.extraFields" :values="values" :files="files"
          :disabled="disabled" v-on="fieldEvents" />
      </details>
    </template>
  </article>
</template>

<style scoped>
.node-card-heading {
  display: grid; grid-template-columns: minmax(0, 1fr) auto auto; align-items: center; gap: 4px 8px;
}
.advanced-node-toggle {
  display: grid; grid-template-columns: auto minmax(0, 1fr); align-items: baseline; gap: 3px 8px;
  min-height: 44px; min-width: 0; padding: 6px 0; text-align: left; background: none; border: 0;
  user-select: none;
}
.advanced-node-toggle strong { font-size: 13px; overflow-wrap: anywhere; color: var(--gold); }
.advanced-node-toggle small { grid-column: 2; font-size: 10px; }
.advanced-node-toggle:disabled { opacity: 1; }
.node-move { font-size: 11px; white-space: nowrap; }
.node-mode-button { width: auto; min-height: 38px; padding: 6px; font-size: 12px; }
.node-extra { margin-top: 14px; border-top: 1px solid #9a794744; }
.node-extra > summary { font-size: 12px; }
</style>
