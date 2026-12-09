<script setup>
import { computed } from 'vue'

const props = defineProps({ info: Object })
const emit = defineEmits(['realign'])
const text = computed(() => {
  const info = props.info
  if (!info) return ''
  if (info.kind === 'api') return '只有 API：可运行，缺少原始画布布局'
  if (info.kind === 'canvas') return '只有画布：可预览，关联同名 API 后才能运行'
  return '画布与 API 重合度 ' + info.percent + '%' + (info.ok ? '' : '（低于要求，可能不是同一个工作流）')
})
</script>

<template>
  <div v-if="info" class="workflow-pairing" :class="{ 'is-warning': info.kind === 'paired' && !info.ok }">
    <span>{{ text }}</span>
    <span v-if="info.duplicates" class="pairing-note">另有 {{ info.duplicates }} 个同名条目，请核对后移除多余的</span>
    <span v-if="info.drift" class="pairing-note">{{ info.drift }} 个节点的旁路/停用与画布不一致</span>
    <button v-if="info.drift" type="button" class="text-button" @click="emit('realign')">按画布同步</button>
  </div>
</template>

<style scoped>
.workflow-pairing { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 10px; margin: 6px 0; color: #d6c3a1; font-size: 13px; }
.workflow-pairing.is-warning { color: #ffb48a; }
.pairing-note { color: #e9cf99; }
</style>
