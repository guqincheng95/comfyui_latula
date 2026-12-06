<script setup>
import { ref } from 'vue'
import GameIcon from './GameIcon.vue'
defineProps({title:String,icon:String,hint:String,roleName:String})
const expanded = ref(true)
</script>
<template>
 <section class="parchment operation-module" :data-operation="roleName" :aria-label="title">
  <div class="operation-heading">
    <button class="operation-toggle" type="button" :aria-expanded="expanded" :aria-label="title"
      @click="expanded = !expanded">
      <span class="module-prop"><GameIcon :name="icon" :size="28" /></span>
      <span class="operation-label"><strong>{{ title }}</strong><small>{{ hint }}</small></span>
      <span aria-hidden="true">{{ expanded ? '▾' : '▸' }}</span>
    </button>
    <slot v-if="expanded" name="action" />
  </div>
  <div v-if="expanded" class="operation-body"><slot /></div>
 </section>
</template>


<style scoped>
.operation-heading { flex-wrap: wrap; }
.operation-toggle {
 display: flex; flex: 1 1 180px; min-width: 0; align-items: center; gap: 12px;
 padding: 0; border: 0; background: none; text-align: left;
}
.operation-label { flex: 1; min-width: 0; }
.operation-label strong { display: block; color: #ecd5ae; font-size: 18px; }
.operation-label small { display: block; margin-top: 5px; }
</style>
