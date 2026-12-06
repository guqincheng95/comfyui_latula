import assert from 'node:assert/strict'
import { expect } from '@playwright/test'

export async function verifyAssemblySave(browser, origin = 'http://127.0.0.1:5173') {
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } })
  try {
    const name = '远程保存回归', type = 'LargeCatalogFixture'
    const address = 'https://assembly.example.invalid/latula/v1/devices/saving'
    const token = 's'.repeat(43)
    const graph = { 1: { class_type: type, inputs: { model: 'a.safetensors' } },
      2: { class_type: 'SaveImage', inputs: { images: [1, 0], filename_prefix: 'test' } } }
    const info = { [type]: { input: { required: { model: [['a.safetensors', 'b.safetensors']] } }, output: ['IMAGE'] },
      SaveImage: { input: { required: { images: ['IMAGE'] } }, output_node: true } }
    for (let i = 0; i < 380; i++) {
      info['UnusedInstalledNode' + i] = { input: { required: { model: [Array.from({ length: 120 }, (_, j) =>
        `models/folder-${i}/model-${j}-${'z'.repeat(48)}.safetensors`)] } } }
    }
    const calls = []
    await page.route('https://assembly.example.invalid/**', route => {
      const request = route.request()
      const headers = { 'Access-Control-Allow-Origin': origin, 'Access-Control-Allow-Headers': 'Authorization, Content-Type' }
      if (request.method() === 'OPTIONS') return route.fulfill({ status: 204, headers })
      if (request.url().includes('/p2p/')) return route.fulfill({ status: 503, headers })
      const endpoint = request.url().split('/').at(-1)
      calls.push(endpoint)
      assert.equal(request.headers().authorization, 'Bearer ' + token)
      return route.fulfill({ headers, json: endpoint === 'object_info' ? info : { system: {} } })
    })
    const button = name => page.getByRole('button', { name, exact: true })
    const disk = () => page.evaluate(() => new Promise((resolve, reject) => {
      const open = indexedDB.open('latula-v1')
      open.onerror = () => reject(open.error)
      open.onsuccess = () => {
        const db = open.result, req = db.transaction('config').objectStore('config').get('main')
        req.onsuccess = () => { db.close(); resolve(req.result) }
        req.onerror = () => reject(req.error)
      }
    }))
    await page.goto(origin)
    await button('装配工作流').click()
    await button('配对远程电脑').click()
    await page.getByLabel('手机配对 JSON').fill(JSON.stringify({ address, token }))
    await page.getByLabel('导入工作流文件').setInputFiles({ name: name + '.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(graph)) })
    await button('测试连接 · 完善自动装配').click()
    await expect(page.getByText('ComfyUI 已连接 · HTTPS 中继，节点字段已更新', { exact: true })).toBeVisible()

    const before = await disk()
    await page.evaluate(() => {
      const put = IDBObjectStore.prototype.put
      IDBObjectStore.prototype.put = function(value, key) {
        if (key === 'main') {
          IDBObjectStore.prototype.put = put
          const request = put.call(this, value, key)
          this.transaction.abort() // The transaction fails even though the write was queued.
          return request
        }
        return put.call(this, value, key)
      }
    })
    await button('保存并装配').click()
    await expect(page.getByRole('alert')).toHaveText('工作流未能保存，请检查手机存储空间后重试。')
    await expect(page.getByLabel('工作流名称')).toHaveValue(name)
    assert.deepEqual(await disk(), before)

    await button('保存并装配').click()
    await expect(button('进入工作流')).toBeVisible()
    const saved = await disk()
    const workflow = saved.workflows.find(item => item.id === saved.activeId)
    assert.equal(workflow.name, name)
    assert.equal(workflow.connection, 'ready')
    assert.equal(workflow.checkedAddress, address)
    assert.deepEqual(Object.keys(workflow.objectInfo).sort(), [type, 'SaveImage'].sort())
    assert.deepEqual(workflow.fields.find(field => field.name === 'model').options, ['a.safetensors', 'b.safetensors'])
    assert.ok(JSON.stringify(saved).length < 30_000)
    assert.deepEqual(calls, ['system_stats', 'object_info'])
    await page.reload()
    await button('装配工作流').click()
    const card = page.locator('.workflow-card').filter({ has: page.getByRole('heading', { name, exact: true }) })
    await expect(card.getByText('当前使用', { exact: true })).toBeVisible()
    await expect(card.locator('.connection')).toContainText('已连接')
    console.log('PASS: large remote catalog is scoped; failed commit keeps the draft; retry and reload retain the verified and equipped workflow.')
  } finally { await page.close() }
}
