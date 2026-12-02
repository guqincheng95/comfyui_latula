<script setup>
import { computed } from 'vue'
const props = defineProps({ field: Object, modelValue: [String, Number], disabled: Boolean })
const emit = defineEmits(['update:modelValue'])
const text = computed({ get: () => props.modelValue, set: value => emit('update:modelValue', value) })
</script>
<template><textarea :id="'field-' + field.id" v-model="text" :disabled="disabled" rows="4" :placeholder="field.label" /></template>
