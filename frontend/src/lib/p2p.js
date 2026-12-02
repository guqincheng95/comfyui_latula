// App-scoped, paired WebRTC data transport. It never forwards arbitrary network addresses.
import { Capacitor, CapacitorHttp } from '@capacitor/core'
import { reactive } from 'vue'
import { remoteAddress, remoteHeaders } from './remote.js'
export const P2P_UPLOAD=500*1024*1024, P2P_DOWNLOAD=2*1024*1024*1024, PREVIEW_LIMIT=32*1024*1024
const BLOCK=16*1024, WINDOW=512*1024
const routes=reactive({}), peers=new Map()
export function remoteRoute(address){return routes[address]||'尚未连接'}
export function dropPeer(address){
 const entry=peers.get(address)
 peers.delete(address)
 entry?.peer?.close()
 entry?.pc?.close()
 delete routes[address]
}
async function signal(address,path,body){
 const headers={...await remoteHeaders(address),'Content-Type':'application/json'}
 if(Capacitor.isNativePlatform()){
  const result=await CapacitorHttp.request({url:address+path,method:body?'POST':'GET',headers,data:body,responseType:'json',disableRedirects:true,connectTimeout:5000,readTimeout:22000})
  if(result.status!==200)throw new Error('信令不可用')
  return typeof result.data==='string'?JSON.parse(result.data):result.data
 }
 const response=await fetch(address+path,{method:body?'POST':'GET',headers,body:body?JSON.stringify(body):undefined,redirect:'error',signal:AbortSignal.timeout(23000)})
 if(!response.ok)throw new Error('信令不可用');return response.json()
}
function eventReady(target,name,ready,ms){
 if(ready())return Promise.resolve()
 return new Promise((resolve,reject)=>{
  const clean=()=>{clearTimeout(timer);target.removeEventListener(name,check);target.removeEventListener('close',fail);target.removeEventListener('error',fail)}
  const fail=()=>{clean();reject(new Error('直连协商失败'))}
  const check=()=>{if(ready()){clean();resolve()}}
  const timer=setTimeout(fail,ms)
  target.addEventListener(name,check);target.addEventListener('close',fail);target.addEventListener('error',fail)
 })
}
async function connect(address,entry){
 const config=await signal(address,'/p2p/config')
 if(peers.get(address)!==entry)throw new Error('连接已关闭')
 if(!Array.isArray(config.stun_servers)||config.stun_servers.length>4||config.stun_servers.some(s=>typeof s!=='string'||!/^stun:[^\s/@?#]+$/.test(s)))throw new Error('信令配置无效')
 const pc=new RTCPeerConnection({iceServers:config.stun_servers.map(urls=>({urls}))});entry.pc=pc
 try{
  const channel=pc.createDataChannel('latula-v1',{ordered:true});channel.binaryType='arraybuffer'
  await pc.setLocalDescription(await pc.createOffer())
  await eventReady(pc,'icegatheringstatechange',()=>pc.iceGatheringState==='complete',10000)
  const answer=await signal(address,'/p2p/offer',{sdp:pc.localDescription.sdp})
  await pc.setRemoteDescription({type:'answer',sdp:answer.sdp})
  await eventReady(channel,'open',()=>channel.readyState==='open',10000)
  if(peers.get(address)!==entry)throw new Error('连接已关闭')
  entry.peer=new DataPeer(pc,channel,()=>{if(peers.get(address)===entry){peers.delete(address);routes[address]='直连断开'}})
  return entry.peer
 }catch(error){pc.close();throw error}
}
// Interactive requests use a ready channel or go straight to the relay.
// Larger uploads can wait for a channel because the relay cannot accept them.
export async function getPeer(value,{waitForDirect=false}={}){
 const address=remoteAddress(value)
 await remoteHeaders(address)
 let entry=peers.get(address)
 if(typeof globalThis.RTCPeerConnection==='function'&&!entry?.peer?.isOpen&&!entry?.pending&&!(entry?.retryAt>Date.now())){
  entry={}
  peers.set(address,entry)
  const attempt=entry
  attempt.pending=connect(address,attempt).catch(()=>{
   attempt.retryAt=Date.now()+45000
   return null
  }).finally(()=>{attempt.pending=null})
 }
 if(waitForDirect&&entry?.pending)await entry.pending
 const peer=peers.get(address)===entry&&entry?.peer?.isOpen?entry.peer:null
 if(peers.get(address)===entry)routes[address]=peer?'P2P 直连':'HTTPS 中继'
 return peer
}
// Exactly one application request per peer; bounded receive windows get ACKed only after the sink writes.
export class DataPeer{
 constructor(pc,channel,onClose=()=>{}){
  this.pc=pc;this.channel=channel;this.onClose=onClose;this.tail=Promise.resolve();this.current=null;this.closed=false
  channel.addEventListener('message',event=>{const c=this.current;if(!c){this.close();return}c.chain=c.chain.then(()=>this.receive(c,event.data)).catch(error=>this.close(error))})
  channel.addEventListener('close',()=>this.close());channel.addEventListener('error',()=>this.close())
  pc.addEventListener('connectionstatechange',()=>{if(['failed','closed'].includes(pc.connectionState))this.close()})
 }
 get isOpen(){return !this.closed&&this.channel.readyState==='open'}
 close(error=new Error('P2P 连接中断；若已提交任务请先核对历史，不会自动重复请求')){
  if(this.closed)return;this.closed=true
  const c=this.current;if(c){clearTimeout(c.timer);c.uploadAck?.reject(error);c.reject(error);this.current=null}
  this.channel.close();this.pc.close();this.onClose()
 }
 send(data){if(!this.isOpen)throw new Error('P2P 连接已断开');this.channel.send(data instanceof ArrayBuffer?data:JSON.stringify(data))}
 touch(c){clearTimeout(c.timer);c.timer=setTimeout(()=>this.close(new Error('P2P 传输超时，请核对任务后重试')),90000)}
 async receive(c,raw){
  if(this.current!==c)throw new Error('不匹配的传输')
  this.touch(c)
  if(raw instanceof ArrayBuffer){
   if(!c.response||raw.byteLength>BLOCK||c.windowSize+raw.byteLength>WINDOW||c.received+raw.byteLength>c.limit||(c.response.length!==null&&c.received+raw.byteLength>c.response.length))throw new Error('结果分块超出约定大小')
   c.parts.push(new Uint8Array(raw));c.windowSize+=raw.byteLength;c.received+=raw.byteLength;return
  }
  if(typeof raw!=='string'||raw.length>16384)throw new Error('无效的直连响应')
  const m=JSON.parse(raw)
  if(m.type==='ack'){
   if(!c.uploadAck||m.offset!==c.uploadAck.offset)throw new Error('上传确认不匹配')
   const ack=c.uploadAck;c.uploadAck=null;ack.resolve();return
  }
  if(m.type==='response'){
   if(c.response||!Number.isInteger(m.status)||m.status<200||m.status>599||typeof m.mime!=='string'||(m.length!==null&&(!Number.isSafeInteger(m.length)||m.length<0||m.length>c.limit)))throw new Error('无效的响应头')
   c.response=m;return
  }
  if(m.type==='window'){
   if(!c.response||m.offset!==c.received||!c.windowSize)throw new Error('不完整的传输窗口')
   const data=new Uint8Array(c.windowSize);let pos=0;for(const p of c.parts){data.set(p,pos);pos+=p.byteLength}
   if(c.sink&&c.response.status>=200&&c.response.status<300)await c.sink(data,c.response)
   else c.output.push(data)
   c.parts=[];c.windowSize=0;c.credited=c.received
   if(c.response.length)c.progress(Math.floor(100*c.received/c.response.length));this.send({type:'ack',offset:c.received});return
  }
  if(m.type==='end'){
   if(!c.response||m.offset!==c.received||c.credited!==c.received||(c.response.length!==null&&c.response.length!==c.received))throw new Error('文件传输未完成')
   clearTimeout(c.timer);this.current=null;c.progress(100);c.resolve({status:c.response.status,mime:c.response.mime,blob:new Blob(c.output,{type:c.response.mime}),bytes:c.received});return
  }
  throw new Error('未知直连消息')
 }
 call(path,{method='GET',body,filename,limit=PREVIEW_LIMIT,sink,progress=()=>{}}={}){
  const job=this.tail.then(()=>this.exchange(path,{method,body,filename,limit,sink,progress}));this.tail=job.catch(()=>{});return job
 }
 async exchange(path,{method,body,filename,limit,sink,progress}){
  if(!this.isOpen)throw new Error('P2P 连接已断开，请重新操作')
  const [route,...query]=path.split('?'),blob=body instanceof Blob?body:new Blob(body===undefined?[]:[body]);let done
  const c={limit,sink,progress,chain:Promise.resolve(),response:null,parts:[],output:[],windowSize:0,received:0,credited:0}
  done=new Promise((resolve,reject)=>{c.resolve=resolve;c.reject=reject});done.catch(()=>{});this.current=c;this.touch(c)
  try{
   this.send({type:'request',method,path:route,query:query.join('?'),length:blob.size,filename,response_limit:limit})
   for(let offset=0;offset<blob.size;){
    const data=await blob.slice(offset,offset+WINDOW).arrayBuffer();this.touch(c)
    for(let pos=0;pos<data.byteLength;pos+=BLOCK)this.send(data.slice(pos,pos+BLOCK))
    offset+=data.byteLength
    const ack=new Promise((resolve,reject)=>{c.uploadAck={offset,resolve,reject}});ack.catch(()=>{});this.send({type:'window',offset});await ack;progress(Math.floor(100*offset/blob.size))
   }
   this.send({type:'end',offset:blob.size});return await done
  }catch(error){this.close(error);throw error}
 }
}
export async function peerJSON(peer,path,options){
 const r=await peer.call(path,options);let data
 try{data=JSON.parse(await r.blob.text())}catch{throw new Error('远程服务没有返回 JSON')}
 if(r.status<200||r.status>=300)throw new Error(typeof data?.detail==='string'?data.detail:'P2P HTTP '+r.status)
 return data
}
