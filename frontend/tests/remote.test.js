import test from 'node:test'
import assert from 'node:assert/strict'
import { parsePairing, saveRemotePairing, remoteHeaders, outputHeaders, removeRemotePairing, savedRemoteAddresses } from '../src/lib/remote.js'
import { checkConnection, queryTask } from '../src/lib/api.js'
const address='https://relay.example.invalid/latula/v1/devices/test-device',token='a'.repeat(43)
test('remote pairing validates HTTPS and confines authorization to its paired result origin',async()=>{
 assert.deepEqual(parsePairing(JSON.stringify({address,token})),{address,token})
 for(const bad of ['http://host/latula/v1/devices/d','https://user:pass@host/latula/v1/devices/d','https://host/latula/v1/devices/d?token=secret','https://host/unrelated'])assert.throws(()=>parsePairing(JSON.stringify({address:bad,token})))
 await saveRemotePairing(JSON.stringify({address,token}))
 assert.deepEqual(await savedRemoteAddresses([address+'/',address,'http://invalid',address+'-unpaired']),[address])
 assert.equal((await remoteHeaders(address)).Authorization,'Bearer '+token)
 await assert.rejects(()=>outputHeaders({url:'https://other.invalid/view',remoteAddress:address}),/不匹配/)
 await removeRemotePairing(address);await assert.rejects(()=>remoteHeaders(address),/尚未配对/)
 assert.deepEqual(await savedRemoteAddresses([address]),[])
})
test('remote source uses same ComfyUI graph and carries authenticated task-scoped result without embedding token',async()=>{
 await saveRemotePairing(JSON.stringify({address,token}))
 const calls=[],old=globalThis.fetch
 globalThis.fetch=async(url,init)=>{
  calls.push({url,init});assert.equal(init.headers.Authorization,'Bearer '+token)
  return new Response(JSON.stringify(url.endsWith('/history/test')?{test:{status:{completed:true},outputs:{'1':{images:[{filename:'test.png'}]}}}}:{system:{}}),{headers:{'Content-Type':'application/json'}})
 }
 try{
  const workflow={id:'1',provider:'comfy',remote:true,address}
  await checkConnection(workflow)
  const result=await queryTask({workflow,remoteId:'test'})
  assert.equal(result.status,'SUCCEEDED');assert.equal(result.outputs[0].remoteAddress,address);assert.ok(result.outputs[0].url.endsWith('&task=test'));assert.ok(!JSON.stringify(result).includes(token));assert.equal((await outputHeaders(result.outputs[0])).Authorization,'Bearer '+token)
  assert.equal(calls.length,3)
 }finally{globalThis.fetch=old;await removeRemotePairing(address)}
})
