import { Capacitor } from '@capacitor/core'
import { vault } from './credentials.js'
const session=new Map()
export function remoteAddress(value){
 let u
 try{u=new URL(value)}catch{throw new Error('远程配对地址无效')}
 if(u.protocol!=='https:'||u.username||u.password||u.search||u.hash||!/^\/latula\/v1\/devices\/[a-zA-Z0-9_-]{1,128}$/.test(u.pathname))throw new Error('请使用拉图连接助手生成的 HTTPS 配对地址')
 return u.origin+u.pathname
}
export function parsePairing(value){
 let data
 try{data=JSON.parse(value)}catch{throw new Error('请粘贴完整的手机配对 JSON')}
 const address=remoteAddress(data?.address)
 if(!/^[a-zA-Z0-9_-]{43,128}$/.test(data?.token||''))throw new Error('远程配对凭据无效')
 return {address,token:data.token}
}
export async function saveRemotePairing(value){
 const {address,token}=parsePairing(value)
 if(Capacitor.isNativePlatform())await vault.set({slot:address,value:token})
 else session.set(address,token)
 return address
}
async function pairedToken(address) {
 return Capacitor.isNativePlatform() ? (await vault.get({slot:address})).value : session.get(address)
}
export async function savedRemoteAddresses(candidates) {
 const addresses=new Set()
 for(const candidate of candidates) {
  try { addresses.add(remoteAddress(candidate)) } catch { /* Ignore old or invalid addresses. */ }
 }
 const saved=await Promise.allSettled([...addresses].map(async address => await pairedToken(address) ? address : null))
 return saved.filter(result=>result.status==='fulfilled' && result.value).map(result=>result.value)
}
export async function remoteHeaders(address){
 if(!address)return {}
 const value=await pairedToken(remoteAddress(address))
 if(!value)throw new Error('此电脑尚未配对，请在装配台重新填写手机配对 JSON')
 return {Authorization:'Bearer '+value}
}
export async function removeRemotePairing(address){
 address=remoteAddress(address)
 if(Capacitor.isNativePlatform())await vault.clear({slot:address})
 else session.delete(address)
}
export function outputAddress(output){
 if(!output.remoteAddress)return ''
 const address=remoteAddress(output.remoteAddress),url=new URL(output.url)
 if(url.origin+url.pathname!==address+'/view'||url.username||url.password||url.hash)throw new Error('远程结果地址不匹配')
 return address
}
export async function outputHeaders(output){return remoteHeaders(outputAddress(output))}
