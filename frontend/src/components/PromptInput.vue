<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'

const props = defineProps({ field: Object, modelValue: [String, Number], disabled: Boolean })
const emit = defineEmits(['update:modelValue'])
const text = computed({ get: () => props.modelValue, set: value => emit('update:modelValue', value) })
const textarea = ref(null)
let frame = 0, observer, width = 0

function fit() {
  cancelAnimationFrame(frame)
  frame = requestAnimationFrame(() => {
    const field = textarea.value
    if (!field) return
    field.style.height = 'auto'
    const border = field.offsetHeight - field.clientHeight
    field.style.height = field.scrollHeight + border + 'px'
  })
}

onMounted(() => {
  fit()
  if (typeof ResizeObserver === 'function') {
    observer = new ResizeObserver(([entry]) => {
      if (entry.contentRect.width === width) return
      width = entry.contentRect.width
      fit()
    })
    observer.observe(textarea.value)
  }
})
watch(() => props.modelValue, () => nextTick(fit))
onBeforeUnmount(() => { cancelAnimationFrame(frame); observer?.disconnect() })
</script>

<template>
  <textarea ref="textarea" :id="'field-' + field.id" v-model="text" class="prompt-autosize" rows="2"
    :disabled="disabled" :placeholder="field.label" @input="fit" />
</template>

<style scoped>
.prompt-autosize {
  display: block;
  min-height: 80px;
  max-height: min(55dvh, 480px);
  resize: none;
  overflow-y: auto;
}
</style>
