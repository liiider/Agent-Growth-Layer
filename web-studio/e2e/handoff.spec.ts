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

test('用自己的文件演练授权、修订和收回，关闭后原工作区不变', async ({
  page,
  context,
}, info) => {
  await context.setOffline(true)
  await page.goto(studio + '#try')
  await page
    .getByLabel('选择本地资料')
    .setInputFiles([
      file('交接.md', '晚班七点交接'),
      file('私有.txt', '排班名单'),
    ])
  await page.getByRole('button', { name: '演练团队交接' }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog).toContainText('交接.md')
  await expect(dialog).not.toContainText('排班名单')
  await dialog.getByRole('button', { name: '共享给 Bob' }).click()
  await expect(dialog.locator('pre')).toHaveText('晚班七点交接')
  await dialog.getByRole('button', { name: /Alice/ }).click()
  await dialog.getByLabel('演练正文').fill('晚班八点交接')
  await dialog.getByRole('button', { name: '发布演练新版' }).click()
  await expect(dialog.locator('pre')).toHaveText('晚班八点交接')
  await expect(dialog).toContainText('第 2 版')
  await page.screenshot({ path: info.outputPath('rehearsal.png') })
  await dialog.getByRole('button', { name: /Alice/ }).click()
  await dialog.getByRole('button', { name: '收回 Bob 的权限' }).click()
  await expect(dialog).toContainText('Bob 暂时无法读取')
  await expect(dialog).not.toContainText('晚班八点交接')
  await expect(dialog).not.toContainText('交接.md')
  await dialog.getByRole('button', { name: '关闭' }).click()
  await expect(page.locator('pre')).toHaveText('晚班七点交接')
  await expect(page.getByLabel('查阅版本')).toHaveValue('1')
  expect(await page.evaluate(() => localStorage.length)).toBe(0)
})

test('复制和下载前可看清范围，只交出指定 Agent 的最新变化', async ({
  page,
}, info) => {
  await page.addInitScript(() => {
    Object.defineProperty(navigator, 'clipboard', {
      value: {
        async writeText(text: string) {
          document.body.dataset.packet = text
        },
      },
    })
  })
  await page.goto(studio + '#try')
  const picker = page.getByLabel('选择本地资料')
  await picker.setInputFiles([
    file('门店.md', '晚班七点交接'),
    file('旧店.txt', '已撤店'),
    file('值班.md', '周五休息'),
  ])
  for (const title of ['值班.md', '门店.md']) {
    await page.getByRole('button', { name: new RegExp(title) }).click()
    await page.getByLabel('关联 Agent').fill('support, ops')
    await page.getByRole('button', { name: '保存关联' }).click()
  }
  const start = page.getByRole('button', { name: '交给 Agent' })
  await page.getByLabel('按 Agent 筛选').selectOption('ops')
  await start.click()
  await expect(page.getByLabel('接收 Agent')).toHaveValue('ops')
  await page.getByRole('dialog').getByRole('button', { name: '关闭' }).click()
  await page.getByLabel('按 Agent 筛选').selectOption('support')
  await start.click()
  const dialog = page.getByRole('dialog')
  const preview = dialog.locator('pre')
  await expect(preview).not.toContainText('周五休息')
  await dialog.getByLabel('包含列表中关联的其他资料').check()
  await dialog.getByLabel('希望 Agent 做什么').fill('写一份值班通知')
  await expect(preview).toContainText('周五休息')
  await expect(preview).not.toContainText('已撤店')
  await page.screenshot({ path: info.outputPath('packet.png') })
  await page.setViewportSize({ width: 375, height: 812 })
  await page.screenshot({ path: info.outputPath('packet-mobile.png') })
  expect(
    await dialog.evaluate((node) => node.scrollWidth <= node.clientWidth),
  ).toBe(true)
  const prepared = await preview.innerText()
  await dialog.getByRole('button', { name: '复制交接内容' }).click()
  await expect(page.locator('body')).toHaveAttribute('data-packet', prepared)
  expect(prepared).toContain('support')
  expect(prepared).toContain('写一份值班通知')
  expect(prepared).toContain('门店.md')
  expect(prepared).toContain('本地文件')
  expect(prepared).toContain('第 1 版')
  expect(prepared).not.toContain('ops')
  await dialog.getByRole('button', { name: '关闭' }).click()
  await picker.setInputFiles(file('门店.md', '晚班八点交接'))
  await expect(page.getByLabel('查阅版本')).toHaveValue('2')
  await start.click()
  await dialog.getByLabel('包含列表中关联的其他资料').check()
  await dialog.getByLabel('只包含新增或更新').check()
  await expect(preview).not.toContainText('周五休息')
  await dialog.getByLabel('接收 Agent').selectOption('ops')
  await dialog.getByLabel('包含列表中关联的其他资料').check()
  await expect(preview).toContainText('周五休息')
  await dialog.getByLabel('接收 Agent').selectOption('support')
  await dialog.getByLabel('包含列表中关联的其他资料').check()
  const download = page.waitForEvent('download')
  await dialog.getByRole('button', { name: '下载 Markdown' }).click()
  const exported = await download
  expect(exported.suggestedFilename()).toBe('agl-handoff.md')
  const contents = await readFile(await exported.path(), 'utf8')
  expect(contents).toContain('晚班八点交接')
  expect(contents).toContain('第 2 版')
  expect(contents).not.toMatch(/晚班七点交接|旧店|周五休息|写一份值班通知/)
})

test('只在主动开启后记住历史，关闭会清除本机副本并保留当前页', async ({
  page,
}) => {
  await page.goto(studio + '#try')
  const picker = page.getByLabel('选择本地资料')
  await picker.setInputFiles(file('门店.md', '早班'))
  await page.getByLabel('关联 Agent').fill('night-shift')
  await page.getByRole('button', { name: '保存关联' }).click()
  await page.getByRole('button', { name: '在此浏览器记住' }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog).toContainText('明文')
  await dialog.getByRole('button', { name: '确认记住' }).click()
  await picker.setInputFiles(file('门店.md', '晚班'))
  await expect(page.getByLabel('查阅版本')).toHaveValue('2')
  await page.getByRole('button', { name: '交给 Agent' }).click()
  await dialog.getByLabel('希望 Agent 做什么').fill('这段任务不保存')
  const saved = page.waitForEvent('download')
  await dialog.getByRole('button', { name: '下载 Markdown' }).click()
  await saved
  await page.reload()
  await expect(page.locator('pre')).toHaveText('晚班')
  await page.getByRole('button', { name: '交给 Agent' }).click()
  await expect(dialog.getByLabel('希望 Agent 做什么')).toHaveValue('')
  await dialog.getByLabel('只包含新增或更新').check()
  await expect(
    dialog.getByRole('button', { name: '复制交接内容' }),
  ).toBeDisabled()
  await dialog.getByRole('button', { name: '关闭' }).click()
  await page.getByLabel('查阅版本').selectOption('1')
  await expect(page.locator('pre')).toHaveText('早班')
  await page.getByRole('button', { name: '已记住' }).click()
  await dialog.getByRole('button', { name: '关闭并清除副本' }).click()
  await expect(page.locator('pre')).toHaveText('早班')
  expect(await page.evaluate(() => localStorage.length)).toBe(0)
  await page.reload()
  await expect(page.getByLabel('资料正文')).toBeVisible()
})

test('手机可以把自己的反馈交给邀请人，公开地址不附带自由文本', async ({
  page,
}, info) => {
  await page.setViewportSize({ width: 375, height: 812 })
  await page.goto(studio + '?lang=en#try')
  await page
    .getByLabel('Choose local files')
    .setInputFiles(file('Private.md', 'sensitive content'))
  await page.locator('.feedback-link').click()
  const dialog = page.getByRole('dialog')
  await dialog.getByLabel('Your feedback').fill('Please add an importer')
  await page.screenshot({ path: info.outputPath('feedback-mobile.png') })
  const download = page.waitForEvent('download')
  await dialog.getByRole('link', { name: 'Download feedback' }).click()
  const text = await readFile(await (await download).path(), 'utf8')
  expect(text).toContain('Please add an importer')
  expect(text).not.toMatch(/Private|sensitive content/)
  for (const link of await dialog.locator('a[target="_blank"]').all()) {
    expect(decodeURIComponent((await link.getAttribute('href'))!)).not.toMatch(
      /importer|Private|sensitive content/,
    )
  }
  expect(
    await dialog.evaluate((node) => node.scrollWidth <= node.clientWidth),
  ).toBe(true)
})
