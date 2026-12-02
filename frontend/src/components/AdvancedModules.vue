<script setup>
import { ref } from 'vue'
import ModuleFields from './ModuleFields.vue'

defineProps({ groups: Array, values: Object, files: Object, disabled: Boolean })
const emit = defineEmits(['file', 'value', 'mask', 'clearMask', 'notice', 'open', 'mode'])
const open = ref(false), expanded = ref({})
function toggle(event) {
  if (event.target !== event.currentTarget) return
  open.value = event.currentTarget.open
  emit('open', open.value)
}
</script>

<template>
  <details class="parchment advanced-modules" @toggle="toggle">
    <summary>高级设置<span v-if="open"> · {{ groups.length }} 个节点</span></summary>
    <template v-if="open">
      <p class="muted">在节点卡片上切换启用、旁路或停用。旁路需要可唯一匹配的上下游连线。</p>
      <article v-for="group in groups" :key="group.id" class="advanced-node" :data-node-id="group.id">
        <div class="node-card-heading">
          <button type="button" class="advanced-node-toggle" :aria-expanded="!!expanded[group.id]"
            :disabled="!group.fields.length" @click="expanded[group.id] = !expanded[group.id]">
            <span aria-hidden="true">{{ expanded[group.id] ? '▾' : '▸' }}</span>
            <strong>{{ group.title }}</strong><small>节点 {{ group.id }} · {{ group.fields.length }} 项</small>
          </button>
          <select v-if="group.control" class="node-mode-button" :aria-label="'节点 ' + group.id + '运行状态'"
            :value="group.control.mode" :disabled="disabled" @change="emit('mode', group.id, $event.target.value)">
            <option value="enabled">启用</option>
            <option value="bypass" :disabled="!group.control.canBypass && group.control.mode !== 'bypass'">旁路</option>
            <option value="muted">停用</option>
          </select>
        </div>
        <ModuleFields v-if="expanded[group.id]" :fields="group.fields" :values="values" :files="files" :disabled="disabled"
          @file="(f,v)=>emit('file',f,v)" @value="(f,v)=>emit('value',f,v)" @mask="f=>emit('mask',f)"
          @clear-mask="f=>emit('clearMask',f)" @notice="emit('notice',$event)" />
      </article>
    </template>
  </details>
</template>

<style scoped>
.node-card-heading { display: flex; align-items: center; gap: 10px; }
.advanced-node-toggle {
  display: flex; align-items: center; flex: 1; min-width: 0; gap: 8px;
  min-height: 44px; padding: 6px 0; text-align: left; background: none; border: 0;
}
.advanced-node-toggle strong { min-width: 0; overflow-wrap: anywhere; color: var(--gold); }
.advanced-node-toggle small { flex-shrink: 0; }
.advanced-node-toggle:disabled { opacity: 1; }
.node-mode-button { width: auto; max-width: 84px; min-height: 40px; padding: 6px 8px; font-size: 13px; }
@media (max-width: 410px) {
  .advanced-node-toggle { display: grid; grid-template-columns: auto minmax(0,1fr); }
  .advanced-node-toggle small { grid-column: 2; }
}
</style>
