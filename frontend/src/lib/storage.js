import { Capacitor } from '@capacitor/core'
import { Preferences } from '@capacitor/preferences'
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
export async function entry(store, mode, action) {
  const connection = await db()
  return new Promise((resolve, reject) => {
    const transaction = connection.transaction(store, mode)
    const request = action(transaction.objectStore(store))
    transaction.oncomplete = () => resolve(request?.result)
    transaction.onerror = () => reject(transaction.error || new Error('本地记录保存失败'))
    transaction.onabort = () => reject(transaction.error || new Error('本地记录保存失败'))
  })
}
export const loadTasks = () => entry('tasks', 'readonly', store => store.getAll())
export const saveTask = task => entry('tasks', 'readwrite', store => store.put(JSON.parse(JSON.stringify(task)), task.id))
export const removeTask = id => entry('tasks', 'readwrite', store => store.delete(id))
export const getThumb = id => entry('thumbs', 'readonly', store => store.get(id))
export const saveThumb = (id, blob) => entry('thumbs', 'readwrite', store => store.put(blob, id))
export const clearThumbs = () => entry('thumbs', 'readwrite', store => store.clear())
const configKey = 'latula-config-v1'
const workbenchKey = 'latula-workbench-v1'
const promptOrdersKey = 'latula-prompt-orders-v1'
let configWrites = Promise.resolve()

async function getConfigPart(nativeKey, recordKey) {
  if (Capacitor.isNativePlatform()) {
    const item = await Preferences.get({ key: nativeKey })
    if (item.value) return JSON.parse(item.value)
  }
  return entry('config', 'readonly', store => store.get(recordKey))
}

export async function loadConfig() {
  const [base, workbench, promptOrders] = await Promise.all([
    getConfigPart(configKey, 'main'),
    getConfigPart(workbenchKey, 'workbench').catch(() => null),
    getConfigPart(promptOrdersKey, 'prompt-orders').catch(() => null),
  ])
  const config = base || {}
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

function saveConfigPart(nativeKey, recordKey, value) {
  const serialized = JSON.stringify(value)
  const write = configWrites.then(() => Capacitor.isNativePlatform()
    ? Preferences.set({ key: nativeKey, value: serialized })
    : entry('config', 'readwrite', store => store.put(JSON.parse(serialized), recordKey)))
  configWrites = write.catch(() => {})
  return write
}

export const saveConfig = config => saveConfigPart(configKey, 'main', config)
export const saveWorkbenchState = state => saveConfigPart(workbenchKey, 'workbench', state)
export const savePromptOrders = orders => saveConfigPart(promptOrdersKey, 'prompt-orders', orders)
