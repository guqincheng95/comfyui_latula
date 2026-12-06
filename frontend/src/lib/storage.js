import { Capacitor } from '@capacitor/core'
import { Preferences } from '@capacitor/preferences'
import { copy, scopeNodeDefinitions, workflowNodeTypes } from './workflow.js'
let connection
export function db() {
  if (!connection) connection = new Promise((resolve, reject) => {
    const req = indexedDB.open('latula-v1', 1)
    req.onupgradeneeded = () => { for (const name of ['config', 'tasks', 'thumbs']) req.result.createObjectStore(name) }
    req.onsuccess = () => resolve(req.result)
    req.onerror = () => reject(new Error('无法打开本地记录，请检查设备存储空间'))
  })
  return connection
}
export async function entry(store, mode, action, strict = false) {
  const connection = await db()
  return new Promise((resolve, reject) => {
    const transaction = strict ? connection.transaction(store, mode, { durability: 'strict' }) : connection.transaction(store, mode)
    let request
    transaction.oncomplete = () => resolve(request?.result)
    transaction.onerror = () => reject(transaction.error || new Error('本地记录保存失败'))
    transaction.onabort = () => reject(transaction.error || new Error('本地记录保存失败'))
    try { request = action(transaction.objectStore(store)) }
    catch (error) { transaction.abort(); reject(error) }
  })
}
export const loadTasks = () => entry('tasks', 'readonly', store => store.getAll())
export const saveTask = task => entry('tasks', 'readwrite', store => store.put(JSON.parse(JSON.stringify(task)), task.id))
export const removeTask = id => entry('tasks', 'readwrite', store => store.delete(id))
export const getThumb = id => entry('thumbs', 'readonly', store => store.get(id))
export const saveThumb = (id, blob) => entry('thumbs', 'readwrite', store => store.put(blob, id))
export const clearThumbs = () => entry('thumbs', 'readwrite', store => store.clear())
const legacyKeys = { main: 'latula-config-v1', workbench: 'latula-workbench-v1', 'prompt-orders': 'latula-prompt-orders-v1' }
const configParts = Object.keys(legacyKeys)
let configWrites = Promise.resolve()

function scopedConfig(config) {
  if (!Array.isArray(config?.workflows)) return config
  return { ...config, workflows: config.workflows.map(workflow => workflow.objectInfo == null ? workflow : {
    ...workflow, objectInfo: scopeNodeDefinitions(workflow.objectInfo, workflowNodeTypes(workflow.graph)),
  }) }
}
const readConfigRecord = key => entry('config', 'readonly', store => store.get(key))
const androidRecord = key => 'android-v2:' + key
const readParts = read => Promise.all(configParts.map(key => key === 'main' ? read(key) : read(key).catch(() => null)))

async function loadConfigParts() {
  if (!Capacitor.isNativePlatform()) return readParts(readConfigRecord)
  const current = await readParts(key => readConfigRecord(androidRecord(key)))
  if (current[0] !== undefined) return current

  // Older APKs sent the entire configuration through the native bridge to a
  // single preference. Migrate once, leaving the old data intact for recovery.
  const legacy = await readParts(async key => {
    const { value } = await Preferences.get({ key: legacyKeys[key] })
    return value ? JSON.parse(value) : readConfigRecord(key)
  })
  legacy[0] = scopedConfig(legacy[0] || {})
  await entry('config', 'readwrite', store => {
    for (const [index, key] of configParts.entries()) {
      if (legacy[index] != null) store.put(legacy[index], androidRecord(key))
    }
  }, true)
  return legacy
}

export async function loadConfig() {
  const [base, workbench, promptOrders] = await loadConfigParts()
  const config = scopedConfig(base || {})
  const matchingWorkbench = workbench?.revision === (config.workbenchRevision || '')
  if (matchingWorkbench) config.drafts = workbench.drafts
  for (const workflow of config.workflows || []) {
    const state = matchingWorkbench ? workbench.modules?.[workflow.id] : null
    if (workflow.runtime && state?.runtime) workflow.runtime = state.runtime
    if (state?.branchNames) workflow.branchNames = state.branchNames
    if (state?.nodePlacement) workflow.nodePlacement = state.nodePlacement
    if (state?.canvasPositions) workflow.canvasPositions = state.canvasPositions
    if (Array.isArray(promptOrders?.[workflow.id])) workflow.promptOrder = promptOrders[workflow.id]
  }
  return config
}

function saveConfigPart(recordKey, value) {
  const snapshot = copy(value) // Pass a plain, stable snapshot, not live Vue proxies.
  const key = Capacitor.isNativePlatform() ? androidRecord(recordKey) : recordKey
  const write = configWrites.then(() => entry('config', 'readwrite', store => store.put(snapshot, key), true))
  configWrites = write.catch(() => {})
  return write
}

export const saveConfig = config => saveConfigPart('main', scopedConfig(config))
export const saveWorkbenchState = state => saveConfigPart('workbench', state)
export const savePromptOrders = orders => saveConfigPart('prompt-orders', orders)
