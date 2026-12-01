import test from 'node:test'
import assert from 'node:assert/strict'
import { DataPeer } from '../src/lib/p2p.js'
const block=16*1024,window=512*1024
class LoopChannel extends EventTarget{
 readyState='open';sent=[];offset=0;request=null;result=new Uint8Array(700000).fill(77);responseOffset=0
 receive(data){queueMicrotask(()=>this.dispatchEvent(new MessageEvent('message',{data}))) }
 next(){const end=Math.min(this.responseOffset+window,this.result.length);for(let i=this.responseOffset;i<end;i+=block)this.receive(this.result.slice(i,Math.min(end,i+block)).buffer);this.responseOffset=end;this.receive(JSON.stringify({type:'window',offset:end}))}
 send(raw){this.sent.push(raw);if(raw instanceof ArrayBuffer){assert.ok(raw.byteLength<=block);this.offset+=raw.byteLength;return}
  const m=JSON.parse(raw)
  if(m.type==='request'){this.request=m;this.offset=0}
  if(m.type==='window'){assert.equal(m.offset,this.offset);this.receive(JSON.stringify({type:'ack',offset:this.offset}))}
  if(m.type==='end'){assert.equal(m.offset,this.request.length);this.responseOffset=0;this.receive(JSON.stringify({type:'response',status:200,mime:'image/png',length:this.result.length}));this.next()}
  if(m.type==='ack'){assert.equal(m.offset,this.responseOffset);if(this.responseOffset===this.result.length)this.receive(JSON.stringify({type:'end',offset:this.responseOffset}));else this.next()}
 }
 close(){this.readyState='closed'}
}
function peer(channel){const pc=new EventTarget();pc.connectionState='connected';pc.close=()=>{};return new DataPeer(pc,channel)}
test('bounded binary uploads and downloads wait for receiver storage acknowledgements',async()=>{
 const c=new LoopChannel(),p=peer(c);let bytes=0,windows=0
 const r=await p.call('/upload/image',{method:'POST',body:new Blob([new Uint8Array(800000)]),filename:'test.png',sink:async b=>{windows++;await new Promise(r=>setTimeout(r,2));assert.ok(b.every(x=>x===77));bytes+=b.length}})
 assert.equal(c.offset,800000);assert.equal(bytes,700000);assert.equal(windows,2);assert.equal(r.bytes,700000);assert.equal(r.blob.size,0);p.close()
})
test('disconnect after submission sends exactly one request and never retries it',async()=>{
 const c=new LoopChannel();c.send=function(raw){this.sent.push(raw);if(typeof raw==='string'&&JSON.parse(raw).type==='end')queueMicrotask(()=>this.dispatchEvent(new Event('close')));else if(typeof raw==='string'&&JSON.parse(raw).type==='window')this.receive(JSON.stringify({type:'ack',offset:JSON.parse(raw).offset}))}
 const p=peer(c);await assert.rejects(()=>p.call('/prompt',{method:'POST',body:'{}'}),/中断/)
 assert.equal(c.sent.filter(x=>typeof x==='string'&&JSON.parse(x).type==='request').length,1)
})
