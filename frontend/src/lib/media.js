import { Capacitor, CapacitorHttp } from '@capacitor/core'
import { Filesystem, Directory } from '@capacitor/filesystem'
import { FileTransfer } from '@capacitor/file-transfer'
import { Share } from '@capacitor/share'
import { getPeer, PREVIEW_LIMIT, P2P_DOWNLOAD } from './p2p.js'
import { outputHeaders, outputAddress } from './remote.js'
import { saveThumb } from './storage'
export async function readOutputBlob(output, onRoute = () => {}){
 const headers=await outputHeaders(output)
 if(output.remoteAddress){const peer=await getPeer(outputAddress(output));if(peer){
  const r=await peer.call('/view'+new URL(output.url).search,{limit:PREVIEW_LIMIT})
  if(r.status!==200)throw new Error(r.status===413?'文件较大，请使用原文件下载': '远程预览失败，HTTP '+r.status)
  onRoute('P2P 直连')
  return r.blob
 }}
 if(output.remoteAddress&&Capacitor.isNativePlatform()){
  const r=await CapacitorHttp.request({url:output.url,method:'GET',headers,disableRedirects:true,connectTimeout:15000,readTimeout:160000,responseType:'arraybuffer'})
  if(r.status!==200)throw new Error('远程文件暂不可用，HTTP '+r.status)
  onRoute('HTTPS 中继')
  const raw=atob(r.data),chunks=[]
  for(let i=0;i<raw.length;i+=65536)chunks.push(Uint8Array.from(raw.slice(i,i+65536),c=>c.charCodeAt(0)))
  const type=Object.entries(r.headers||{}).find(([k])=>k.toLowerCase()==='content-type')?.[1]||'application/octet-stream'
  return new Blob(chunks,{type})
 }
 const response=await fetch(output.url,{headers,redirect:output.remoteAddress?'error':undefined})
 if(!response.ok)throw new Error('原文件暂不可用，HTTP '+response.status)
 if(output.remoteAddress)onRoute('HTTPS 中继')
 return response.blob()
}
export async function downloadOutput(output, onProgress = () => {}) {
  if (!/^https?:\/\//i.test(output.url)) throw new Error('不支持的文件地址')
  const filename = (output.filename || 'latula-result').replace(/[^a-zA-Z0-9._-]/g, '_')
  if (Capacitor.isNativePlatform()) {
    await Filesystem.mkdir({ path: 'latula', directory: Directory.Cache, recursive: true }).catch(() => {})
    const path='latula/' + Date.now() + '-' + filename
    const target = await Filesystem.getUri({ directory: Directory.Cache, path })
    const peer=output.remoteAddress?await getPeer(outputAddress(output),{waitForDirect:true}):null
    if(peer){
      try{
       let first=true
       const r=await peer.call('/view'+new URL(output.url).search,{limit:P2P_DOWNLOAD,progress:onProgress,sink:async bytes=>{
        let binary='';for(let i=0;i<bytes.length;i+=16384)binary+=String.fromCharCode(...bytes.subarray(i,i+16384))
        const chunk={directory:Directory.Cache,path,data:btoa(binary)}
        if(first){await Filesystem.writeFile(chunk);first=false}else await Filesystem.appendFile(chunk)
       }})
       if(r.status!==200)throw new Error('原文件下载失败，HTTP '+r.status)
       if(first)await Filesystem.writeFile({directory:Directory.Cache,path,data:''})
       const stat=await Filesystem.stat({directory:Directory.Cache,path});if(stat.size!==r.bytes)throw new Error('文件保存不完整')
      }catch(error){await Filesystem.deleteFile({directory:Directory.Cache,path}).catch(()=>{});throw error}
      await Share.share({title:'拉图 · 保存或分享作品',url:target.uri,dialogTitle:'选择保存位置或分享应用'});return
    }
    const listener = await FileTransfer.addListener('progress', event => { if (event.contentLength > 0) onProgress(Math.round(event.bytes / event.contentLength * 100)) })
    try {
      await FileTransfer.downloadFile({ url: output.url, path: target.uri, progress: true, headers: await outputHeaders(output), disableRedirects: !!output.remoteAddress })
      await Share.share({ title: '拉图 · 保存或分享作品', url: target.uri, dialogTitle: '选择保存位置或分享应用' })
    } finally { await listener.remove() }
    return
  }
  const blob = await readOutputBlob(output)
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url; link.download = filename; link.click()
  setTimeout(() => URL.revokeObjectURL(url), 60000)
}
export function thumbKey(task, output) { return task.id + ':' + output.id }
export async function saveMediaThumb(task, output, media) {
  const width = media.naturalWidth || media.videoWidth
  const height = media.naturalHeight || media.videoHeight
  if (!width || !height) return
  const scale = Math.min(1, 400 / Math.max(width, height))
  const canvas = document.createElement('canvas')
  canvas.width = Math.max(1, Math.round(width * scale))
  canvas.height = Math.max(1, Math.round(height * scale))
  canvas.getContext('2d').drawImage(media, 0, 0, canvas.width, canvas.height)
  const blob = await new Promise(resolve => canvas.toBlob(resolve, 'image/jpeg', 0.78))
  if (blob) await saveThumb(thumbKey(task, output), blob)
}
export async function captureThumb(task, output) {
  if (output.kind === 'audio') return null
  let privateUrl=''
  if(output.remoteAddress){try{privateUrl=URL.createObjectURL(await readOutputBlob(output))}catch{return null}}
  return new Promise(resolve => {
    const media = document.createElement(output.kind === 'video' ? 'video' : 'img')
    let done = false
    const finish = result => { if (done) return; done = true; clearTimeout(timer); if(privateUrl)URL.revokeObjectURL(privateUrl); if (media.tagName === 'VIDEO') { media.pause(); media.removeAttribute('src'); media.load() } resolve(result) }
    const render = () => {
      try {
        const width = media.videoWidth || media.naturalWidth, height = media.videoHeight || media.naturalHeight
        if (!width || !height) return finish(null)
        const canvas = document.createElement('canvas')
        canvas.width = Math.min(400, width); canvas.height = Math.round(canvas.width * height / width)
        canvas.getContext('2d').drawImage(media, 0, 0, canvas.width, canvas.height)
        canvas.toBlob(async blob => { if (blob) { try { await saveThumb(thumbKey(task, output), blob) } catch {} } finish(blob) }, 'image/jpeg', 0.78)
      } catch { finish(null) }
    }
    const timer = setTimeout(() => finish(null), 15000)
    media.crossOrigin = 'anonymous'
    media.onerror = () => finish(null)
    if (output.kind === 'video') {
      media.preload = 'metadata'; media.muted = true; media.playsInline = true
      media.onloadedmetadata = () => { media.currentTime = Math.min(0.05, (media.duration || 1) / 2) }
      media.onloadeddata = () => { if (!media.duration) render() }
      media.onseeked = render
    } else media.onload = render
    media.src = privateUrl || output.url
  })
}
export async function clearNativeCache() {
  if (Capacitor.isNativePlatform()) await Filesystem.rmdir({ directory: Directory.Cache, path: 'latula', recursive: true }).catch(() => {})
}
