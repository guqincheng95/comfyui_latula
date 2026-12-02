<script setup>
import { ref,onMounted,onBeforeUnmount } from 'vue'
import { readOutputBlob,saveMediaThumb } from '../lib/media'
const props=defineProps({task:Object,output:Object})
const src=ref(''),message=ref('点击载入远程原文件'),loading=ref(false),route=ref('')
let live=true
async function load(){
 if(loading.value)return
 loading.value=true;message.value='正在从电脑取回文件…'
 try{const blob=await readOutputBlob(props.output,path=>{if(live)route.value=path});if(live){if(src.value)URL.revokeObjectURL(src.value);src.value=URL.createObjectURL(blob);message.value=''}}catch(e){message.value=e.message||'远程文件暂不可用'}finally{loading.value=false}
}
function cacheMedia(event){
 if(props.task)saveMediaThumb(props.task,props.output,event.currentTarget).catch(()=>{})
}
onMounted(()=>{if(props.output.kind==='image')load()})
onBeforeUnmount(()=>{live=false;if(src.value)URL.revokeObjectURL(src.value)})
</script>
<template><template v-if="src"><img v-if="output.kind==='image'" :src="src" alt="远程生成结果" @load="cacheMedia"/><video v-else-if="output.kind==='video'" :src="src" controls playsinline @loadeddata="cacheMedia"/><audio v-else :src="src" controls/><small v-if="route" class="muted">预览来源 · {{route}}</small></template><div v-else class="notice"><p>{{message}}</p><button class="wood-button small" :disabled="loading" @click="load">载入原文件</button></div></template>
