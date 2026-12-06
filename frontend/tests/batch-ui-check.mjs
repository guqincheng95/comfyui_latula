import assert from 'node:assert/strict'
import { expect } from '@playwright/test'

const first = 'https://relay.example.invalid/latula/v1/devices/batch-one'
const second = 'https://relay.example.invalid/latula/v1/devices/batch-two'
const token = id => id.repeat(43)
const graph = value => ({ 1: { class_type: 'PrimitiveStringMultiline', inputs: { value } } })
const canvas = (type = 'PrimitiveStringMultiline') => ({ nodes: [{ id: 1, type, pos: [111, 212] }] })
const jsonFile = (name, data) => ({ name: name + '.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(data)) })

export async function verifyBatchImport(browser, origin = 'http://127.0.0.1:5173') {
  const page = await browser.newPage({ viewport: { width: 320, height: 780 } })
  try {
    const requests = []
    await page.route('https://relay.example.invalid/**', route => {
      const request = route.request()
      const headers = { 'Access-Control-Allow-Origin': origin, 'Access-Control-Allow-Headers': 'Authorization, Content-Type' }
      if (request.method() === 'OPTIONS') return route.fulfill({ status: 204, headers })
      if (request.url().includes('/p2p/')) return route.fulfill({ status: 503, headers })
      requests.push([request.url(), request.headers().authorization])
      return route.fulfill({ headers, json: request.url().endsWith('/system_stats') ? { system: {} } : {} })
    })
    const button = name => page.getByRole('button', { name, exact: true })
    const label = name => page.getByLabel(name, { exact: true })
    const text = (root, name) => root.getByText(name, { exact: true })
    const card = name => page.locator('.workflow-card').filter({ has: page.getByRole('heading', { name, exact: true }) })
    const row = name => page.locator('.batch-row').filter({ has: text(page, name) })
    const pairField = label('手机配对 JSON')
    const computer = label('已配对的电脑')
    const apiPicker = label('批量选择 API 工作流')
    async function pair(name, address, credential) {
      await button('配对远程电脑').click()
      await pairField.fill(JSON.stringify({ address, token: credential }))
      await label('导入工作流文件').setInputFiles(jsonFile(name, graph(name)))
      await page.getByRole('heading', { name: '完整工作流已装配', exact: true }).waitFor()
      await button('保存配置').click()
      await expect(card(name)).toBeVisible()
    }
    const saved = () => page.evaluate(() => new Promise(resolve => {
      const request = indexedDB.open('latula-v1')
      request.onsuccess = () => {
        const database = request.result
        const read = database.transaction('config').objectStore('config').get('main')
        read.onsuccess = () => { database.close(); resolve(read.result) }
      }
    }))
    await page.goto(origin)
    await button('装配工作流').click()
    await pair('装配回归电脑一', first, token('a'))
    await pair('装配回归电脑二', second, token('b'))
    await button('批量导入工作流').click()
    await expect(computer).toHaveValue('')
    await computer.selectOption(second)
    await expect(pairField).toHaveValue('')
    await apiPicker.setInputFiles([
      jsonFile('联合装配 (API Format)', graph('old')), jsonFile('只有参数_API', graph('separate')),
      jsonFile('错组_API', graph('mismatch')), jsonFile('错误入口', canvas()),
    ])
    await expect(text(page, '请选择「画布工作流」入口导入此文件')).toBeVisible()
    await label('批量选择 画布工作流').setInputFiles([
      jsonFile('联合装配_画布', canvas()), jsonFile('只有布局_canvas', canvas()), jsonFile('错组_画布', canvas('KSampler')),
    ])
    await expect(text(row('联合装配'), 'API 已装配')).toBeVisible()
    await expect(text(row('联合装配'), '画布已装配')).toBeVisible()
    await expect(row('错组').getByText(/节点不匹配/)).toBeVisible()
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 320)
    await button('导入 3 个工作流').click()
    await expect(card('联合装配')).toHaveCount(1)
    await expect(text(card('只有参数'), '画布未导入')).toBeVisible()
    await expect(text(card('只有布局'), 'API 未导入')).toBeVisible()
    await expect(card('错组')).toHaveCount(0)
    const previous = (await saved()).workflows.find(workflow => workflow.name === '联合装配')
    assert.equal(previous.address, second)
    assert.equal(previous.remote, true)

    await card('联合装配').getByRole('button', { name: '编辑', exact: true }).click()
    await expect(computer).toHaveValue(second)
    await button('测试连接 · 完善自动装配').click()
    await expect(text(page, 'ComfyUI 已连接 · HTTPS 中继，节点字段已更新')).toBeVisible()
    assert.deepEqual(requests, ['system_stats', 'object_info'].map(path => [second + '/' + path, 'Bearer ' + token('b')]))
    await button('保存配置').click()

    await button('批量导入工作流').click()
    await computer.selectOption(first)
    await apiPicker.setInputFiles(jsonFile('联合装配_API', graph('updated')))
    await expect(row('联合装配').getByText(/同名版本已存在/)).toBeVisible()
    await expect(button('导入 0 个工作流')).toBeDisabled()
    await label('覆盖已有条目的同名版本').check()
    await button('导入 1 个工作流').click()
    await expect(card('联合装配')).toHaveCount(1)
    const config = await saved()
    const updated = config.workflows.find(workflow => workflow.name === '联合装配')
    assert.equal(updated.id, previous.id)
    assert.equal(updated.address, second)
    assert.equal(updated.graph['1'].inputs.value, 'updated')
    assert.deepEqual(updated.canvas.nodes['1'].pos, [111, 212])
    assert.ok(!JSON.stringify(config).includes(token('a')) && !JSON.stringify(config).includes(token('b')))
    await card('联合装配').getByRole('button', { name: '装配', exact: true }).click()
    await expect(text(card('联合装配'), '当前使用')).toBeVisible()
    await expect.poll(async () => (await saved()).activeId).toBe(previous.id)
    await page.reload()
    await button('进入工作流').click()
    await expect(page.getByRole('heading', { level: 1, name: '联合装配', exact: true })).toBeVisible()
    const workbenchFiles = page.locator('.workflow-files')
    await expect(text(workbenchFiles, 'API 已装配')).toBeVisible()
    await expect(text(workbenchFiles, '画布已装配')).toBeVisible()
    await button('进入画布').click()
    await expect(page.getByRole('region', { name: '工作流画布', exact: true })).toBeVisible()
    console.log('PASS: two batch pickers, graph/canvas merge, mismatch isolation, saved device selection, opt-in replacement and persisted statuses.')
  } finally {
    await page.close()
  }
}
