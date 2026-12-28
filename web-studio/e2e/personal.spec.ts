import { expect, test } from '@playwright/test'
import { readFile } from 'node:fs/promises'
import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'

const studio = pathToFileURL(
  resolve('../src/agl/server/sample/index.html'),
).href

function file(name: string, text: string) {
  return { name, mimeType: 'text/plain', buffer: Buffer.from(text) }
}

test('使用自己的资料，不登录、不上传，能带着历史再次打开', async ({
  page,
  context,
}, info) => {
  const requests: string[] = []
  page.on('request', (request) => {
    if (/^https?:/.test(request.url())) requests.push(request.url())
  })
  await context.setOffline(true)
  await page.goto(studio)
  await page.getByRole('link', { name: '用自己的资料试试' }).click()
  await expect(page.getByRole('heading', { name: '个人工作区' })).toBeVisible()
  await expect(page.getByLabel('体验身份')).toHaveCount(0)
  await page.screenshot({ path: info.outputPath('start.png'), fullPage: true })
  const picker = page.getByLabel('选择本地资料')
  const manual = file('安装.md', '打开容器启动服务。')
  await expect(picker).toBeHidden()
  await picker.setInputFiles([manual, file('值班.txt', '今晚联系店长。')])
  await page.getByRole('button', { name: /安装.md/ }).click()
  await expect(
    page.getByText('打开容器启动服务。', { exact: true }).last(),
  ).toBeVisible()
  await page.getByLabel('关联 Agent').fill('support, after-sales')
  await page.getByRole('button', { name: '保存关联' }).click()
  await picker.setInputFiles(manual)
  await expect(page.getByRole('status')).toContainText('没有变化')
  await picker.setInputFiles(file('安装.md', '离线双击即可。'))
  await expect(page.getByLabel('查阅版本')).toHaveValue('2')
  await page.getByRole('searchbox').fill('双击')
  await expect(page.locator('pre mark')).toHaveText('双击')
  await expect(page.getByRole('button', { name: /值班.txt/ })).toHaveCount(0)
  await page.getByRole('searchbox').clear()
  await page.getByLabel('按 Agent 筛选').selectOption({ label: 'after-sales' })
  await expect(page.getByRole('button', { name: /值班.txt/ })).toHaveCount(0)
  await page.getByLabel('查阅版本').selectOption('1')
  await expect(page.locator('pre')).toHaveText('打开容器启动服务。')
  const extract = page.waitForEvent('download')
  await page.getByRole('button', { name: '导出 1 份最新版 TXT' }).click()
  const contents = await readFile(await (await extract).path(), 'utf8')
  expect(contents).toContain('离线双击即可。')
  expect(contents).not.toContain('打开容器')
  expect(contents).not.toContain('店长')
  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: '保存到电脑' }).click()
  const backup = await download
  const path = await backup.path()
  const snapshot = await readFile(path, 'utf8')
  expect(snapshot).not.toContain('晴川商店')
  expect(snapshot).toContain('今晚联系店长。')
  await page.reload()
  await expect(page.getByText('安装.md')).toHaveCount(0)
  await picker.setInputFiles(file(backup.suggestedFilename(), snapshot))
  await page.getByRole('button', { name: /安装.md/ }).click()
  await expect(page.locator('pre')).toHaveText('离线双击即可。')
  await expect(page.getByLabel('查阅版本').locator('option')).toHaveCount(2)
  await expect(page.getByLabel('关联 Agent')).toHaveValue(
    'support, after-sales',
  )
  await page.getByRole('button', { name: '反馈体验' }).click()
  const draft = page.getByRole('dialog')
  await draft.getByLabel('反馈类型').selectOption({ label: '需要帮助' })
  const address = new URL(
    (await draft
      .getByRole('link', { name: '在 GitHub 填写' })
      .getAttribute('href'))!,
  )
  expect(address.origin).toBe('https://github.com')
  expect(address.pathname).toBe('/liiider/Agent-Growth-Layer/issues/new')
  expect(address.searchParams.get('title')).toContain('需要帮助')
  const body = address.searchParams.get('body')!
  expect(body).toContain('个人工作区')
  expect(body).toMatch(/0\.8\.0a\d+/)
  for (const privateText of [
    '安装.md',
    '离线双击',
    '今晚联系',
    'support',
    'after-sales',
    'file://',
  ])
    expect(body).not.toContain(privateText)
  await draft.getByRole('button', { name: '关闭' }).click()
  await page.screenshot({
    path: info.outputPath('personal.png'),
    fullPage: true,
  })
  await page.getByRole('link', { name: '示例工作区' }).click()
  await expect(page.getByRole('button', { name: /退换货手册/ })).toBeVisible()
  await expect(page.getByText('安装.md')).toHaveCount(0)
  await page.getByRole('link', { name: '用自己的资料试试' }).click()
  await expect(page.getByRole('button', { name: /安装.md/ })).toBeVisible()
  expect(
    await page.evaluate(() => [localStorage.length, sessionStorage.length]),
  ).toEqual([0, 0])
  expect(requests).toEqual([])
})

test('手机直接粘贴、编辑修订，异常文件不会覆盖资料', async ({ page }, info) => {
  await page.setViewportSize({ width: 375, height: 812 })
  await page.goto(studio + '#try')
  const picker = page.getByLabel('选择本地资料')
  await picker.setInputFiles(file('损坏.agl.json', '{"records":[{}]}'))
  await expect(page.getByRole('alert')).toContainText('工作区文件')
  await picker.setInputFiles(file('二进制.txt', 'a\u0000b'))
  await expect(page.getByRole('alert')).toContainText('UTF-8')
  await page.getByLabel('资料标题').fill('门店交接')
  await page
    .getByLabel('资料正文')
    .fill('<img src=x onerror=alert(1)> 晚上 7 点。')
  await page.getByRole('button', { name: '加入工作区' }).click()
  await expect(page.locator('pre')).toContainText('<img')
  await expect(page.locator('img')).toHaveCount(0)
  await page.getByRole('button', { name: '记录新版' }).click()
  const form = page.getByRole('dialog')
  await form.getByLabel('资料正文').fill('晚上 8 点。')
  await form.getByRole('button', { name: '保存新版' }).click()
  await expect(page.locator('pre')).toHaveText('晚上 8 点。')
  await picker.setInputFiles([
    file('说明.txt', '示例'),
    file('说明.txt', '同名'),
  ])
  await expect(page.getByRole('alert')).toContainText('同名')
  await expect(page.getByRole('button', { name: /说明.txt/ })).toHaveCount(0)
  await expect(page.locator('pre')).toHaveText('晚上 8 点。')
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true)
  await page.screenshot({
    path: info.outputPath('personal-mobile.png'),
    fullPage: true,
  })
})

test('只复制所选版本，移出本页副本后重新保存不含该资料', async ({ page }) => {
  await page.addInitScript(() => {
    Object.defineProperty(navigator, 'clipboard', {
      value: {
        async writeText(value: string) {
          document.body.dataset.copied = value
        },
      },
    })
  })
  await page.goto(studio + '#try')
  const picker = page.getByLabel('选择本地资料')
  await picker.setInputFiles([
    file('交接.md', '上午交接'),
    file('保留.txt', '留下'),
  ])
  await picker.setInputFiles(file('交接.md', '晚上交接'))
  await expect(page.getByLabel('查阅版本')).toHaveValue('2')
  await page.getByLabel('查阅版本').selectOption('1')
  await page.getByRole('button', { name: '复制正文' }).click()
  await expect(page.locator('body')).toHaveAttribute('data-copied', '上午交接')
  await page.getByRole('button', { name: '回到最新版' }).click()
  const remove = page.getByRole('button', { name: '移出工作区' })
  await remove.click()
  const dialog = page.getByRole('dialog')
  await expect(dialog).toContainText('交接.md')
  await dialog.getByRole('button', { name: '取消' }).click()
  await expect(page.locator('pre')).toHaveText('晚上交接')
  await remove.click()
  await dialog.getByRole('button', { name: '确认移出' }).click()
  await expect(page.locator('pre')).toHaveText('留下')
  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: '保存到电脑' }).click()
  const contents = await readFile(await (await download).path(), 'utf8')
  expect(contents).toContain('保留.txt')
  expect(contents).not.toContain('交接')
})
