<script setup>
import GameIcon from './GameIcon.vue'
defineProps({ hasApi: Boolean, hasCanvas: Boolean })
</script>

<template>
  <div class="workflow-files" aria-label="工作流版本">
    <span class="workflow-file-badge" :class="{ 'is-present': hasApi }">
      <GameIcon name="book" :size="16" />{{ hasApi ? 'API 已装配' : 'API 未导入' }}
    </span>
    <span class="workflow-file-badge" :class="{ 'is-present': hasCanvas }">
      <GameIcon name="canvas" :size="16" />{{ hasCanvas ? '画布已装配' : '画布未导入' }}
    </span>
  </div>
</template>
