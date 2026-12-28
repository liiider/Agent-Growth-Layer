import { expect, test } from '@playwright/test'
import { resolve } from 'node:path'

test('只读已选目录的顶层文本，连续接收修订，断开后只读副本', async ({
  page,
}, info) => {
  // Supply a private directory instead of driving the operating system's picker.
  // Subsequent enumeration, getFile and reads use the browser's own handles.
  await page.route('**/try-folder.html', (route) =>
    route.fulfill({
      path: resolve('../src/agl/server/sample/index.html'),
      contentType: 'text/html',
    }),
  )
  await page.addInitScript(() => {
    Object.defineProperty(window, 'showDirectoryPicker', {
      value: async ({ mode }: { mode: string }) => {
        if (mode !== 'read') throw Error('Expected read-only picker')
        const root = await navigator.storage.getDirectory()
        return root.getDirectoryHandle('shop')
      },
    })
  })
  await page.goto('/try-folder.html#try')
  await page.evaluate(async () => {
    const root = await navigator.storage.getDirectory()
    const dir = await root.getDirectoryHandle('shop', { create: true })
    const nested = await dir.getDirectoryHandle('private', { create: true })
    for (const [folder, name] of [
      [dir, '原件.md'],
      [dir, '.hidden.txt'],
      [dir, 'key.env'],
      [dir, '客户名单.csv'],
      [dir, '合同.docx'],
      [dir, '发票.pdf'],
      [nested, '机密.md'],
    ] as const) {
      const file = await folder.getFileHandle(name, { create: true })
      const stream = await file.createWritable()
      await stream.write('第一天')
      await stream.close()
    }
  })
  const revise = (text: string) =>
    page.evaluate(async (value) => {
      const dir = await (
        await navigator.storage.getDirectory()
      ).getDirectoryHandle('shop')
      const file = await dir.getFileHandle('原件.md')
      const stream = await file.createWritable()
      await stream.write(value)
      await stream.close()
    }, text)
  await page.getByRole('button', { name: '连接文件夹' }).click()
  await expect(page.locator('pre')).toHaveText('第一天')
  await expect(page.locator('.local-results button')).toHaveCount(1)
  await expect(page.getByRole('button', { name: '记录新版' })).toHaveCount(0)
  await page.getByLabel('关联 Agent').fill('support')
  await page.getByRole('button', { name: '保存关联' }).click()
  await revise('第二天')
  await expect(page.locator('pre')).toHaveText('第二天', { timeout: 25000 })
  await expect(page.getByLabel('查阅版本')).toHaveValue('2')
  await expect(page.getByLabel('关联 Agent')).toHaveValue('support')
  await page.screenshot({ path: info.outputPath('folder.png') })
  await revise('第三天')
  await page.getByRole('button', { name: '立即读取' }).click()
  await expect(page.locator('pre')).toHaveText('第三天')
  await page.getByRole('button', { name: '停止并保留副本' }).click()
  await expect(page.getByRole('button', { name: '记录新版' })).toBeVisible()
  await expect(page.getByLabel('查阅版本').locator('option')).toHaveCount(3)
})
