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
.node-mode-button { width: auto; min-height: 38px; padding: 6px;…16085 tokens truncated…ack{display:grid;grid-template-columns:repeat(auto-fit,minmax(125px,1fr));gap:10px;margin:18px 0}.module-item{border:1px solid #6e5738;background:linear-gradient(145deg,#251e1c,#111a24);min-width:0;border-radius:4px;transition:border-color .15s,box-shadow .15s}.module-item.selected{border-color:#edc781;box-shadow:inset 0 0 15px #d0a05c22,0 0 10px #d0a05c33}.module-item>button{display:flex;align-items:center;flex-direction:column;gap:8px;width:100%;padding:16px 8px;background:none;border:0;min-height:140px}.module-item strong{font-size:13px;overflow-wrap:anywhere}.module-prop{display:grid;place-items:center;width:52px;height:52px;background:#573d25;clip-path:polygon(25% 0,75% 0,100% 25%,100% 75%,75% 100%,25% 100%,0 75%,0 25%);color:#f2cc83}.module-item .check-label{justify-content:center;padding:6px;border-top:1px solid #8c704633}.node-state{display:flex;align-items:center;gap:10px;margin:12px 0;min-width:0}.node-state>span{flex:1;font-size:12px;min-width:0;overflow-wrap:anywhere}.node-state small{display:block}.node-state select{width:52%;font-size:12px;padding:8px}.metadata-import,.reference-add{display:flex;align-items:center;gap:10px;position:relative;cursor:pointer;min-height:44px;margin:14px 0;color:#efd397;font-size:13px}.metadata-import input,.reference-add input{position:absolute;inset:0;opacity:0;cursor:pointer}.reference-rack{padding:16px 0;border-block:1px solid #9a794744;margin:18px 0}.mask-tools{display:flex;align-items:center;flex-wrap:wrap;gap:10px;margin:12px 0}.mask-tools .selected{border-color:#f4d58e;color:#fff0cf}.mask-scrim{z-index:50;padding:12px}.mask-editor{width:min(760px,100%);max-height:94dvh;overflow:auto;padding:18px;margin:0}.mask-editor h2{font-size:21px}.mask-canvas{display:block;max-width:100%;width:100%;height:auto;max-height:58dvh;object-fit:contain;background:#111;touch-action:none;border:1px solid #917044}.brush-size{display:flex;align-items:center;gap:12px;margin:12px 0;font-size:12px}.brush-size input{flex:1;width:auto;min-width:0;padding:0}.mask-editor .section-heading{gap:12px;align-items:flex-start}
.mask-canvas{width:auto;height:auto;max-width:100%;max-height:55dvh;margin-inline:auto;object-fit:initial}
.operation-heading{display:flex;align-items:center;gap:12px;border-bottom:1px solid #9a794744;padding-bottom:15px}.operation-heading>div{flex:1;min-width:0}.operation-heading h3{font-size:18px;margin:0 0 6px}.operation-heading small{font-size:11px;line-height:1.6}.operation-heading .module-prop{flex-shrink:0;width:44px;height:44px}.operation-body>.field-group:last-child{margin-bottom:0}.module-empty{font-size:12px;padding:8px 0;line-height:1.8}.workbench-note{font-size:12px;line-height:1.8;margin-bottom:18px}.advanced-node{border:1px solid #8c70464d;background:#11192266;margin:12px 0;padding:13px}.advanced-node summary strong{font-size:13px;overflow-wrap:anywhere}.advanced-node summary small{display:block;margin:6px 0 0 17px;font-size:10px}.advanced-node .reference-rack{padding:0}.result-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;margin-top:16px}.result-grid>button{padding:0;border:1px solid #8c7046;background:#111922;overflow:hidden;border-radius:3px}.operation-module .reference-rack{border:0;margin-bottom:0;padding-bottom:0}.operation-module .operation-heading>.text-button{flex-shrink:0;font-size:11px;padding:8px 0}

/* Keep endpoint URLs, node titles, and imported option text inside narrow screens. */
.interior-shell { overflow-x: clip; overflow-wrap: anywhere; }
.page-body, .parchment, .field-group, .section-heading > div, .field-heading > label { min-width: 0; }
.pairing-address { overflow-wrap: anywhere; user-select: text; }
.mapping-row { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.mapping-row small { min-width: 0; }
.workflow-import > strong, .workflow-import > small { max-width: 100%; }
.workbench-section-heading { display:flex; align-items:center; justify-content:space-between; gap:12px; margin:18px 0 10px; }
.workbench-section-heading h2 { color:var(--gold); font-size:16px; }
.workbench-section-heading, .advanced-modules { scroll-margin-top:calc(94px + env(safe-area-inset-top)); }
@media (max-width: 350px) {
  .mapping-row { grid-template-columns: minmax(0, 1fr); }
}
