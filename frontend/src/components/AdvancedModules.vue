<script setup>
import WorkbenchNode from './WorkbenchNode.vue'

defineProps({ groups: Array, values: Object, files: Object, disabled: Boolean, open: Boolean })
const emit = defineEmits(['file', 'value', 'mask', 'clearMask', 'notice', 'open', 'mode', 'move', 'back'])
</script>

<template>
  <details class="parchment advanced-modules" :open="open" @toggle="emit('open', $event.currentTarget.open)">
    <summary>高级设置<span v-if="open"> · {{ groups.length }} 个节点</span></summary>
    <template v-if="open">
      <button type="button" class="text-button" @click="emit('back')">返回常用设置</button>
      <p class="muted">长按节点标题可提到常用。</p>
      <WorkbenchNode v-for="group in groups" :key="group.id" :group="group" :values="values" :files="files"
        :disabled="disabled" advanced @file="(f,v)=>emit('file',f,v)" @value="(f,v)=>emit('value',f,v)"
        @mask="f=>emit('mask',f)" @clear-mask="f=>emit('clearMask',f)" @notice="emit('notice',$event)"
        @mode="(id,mode)=>emit('mode',id,mode)" @move="(id,placement)=>emit('move',id,placement)" />
      <p v-if="!groups.length" class="module-empty muted">这里还没有收纳的节点。</p>
    </template>
  </details>
</template>
