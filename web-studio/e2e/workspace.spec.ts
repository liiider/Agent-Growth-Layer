import { expect, test } from '@playwright/test'
import type { Page } from '@playwright/test'
import { readFile } from 'node:fs/promises'
import { mockClipboard } from './clipboard'

async function login(page: Page, key: string) {
  await page.getByLabel('个人密钥', { exact: true }).fill(key)
  await page.getByRole('button', { name: '进入工作区' }).click()
}

async function checkWidth(page: Page) {
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBeTruthy()
}

test('首次登录可从空工作区找到来源配置步骤', async ({ page }, info) => {
  await page.route('**/api/v1/admin/workspace', async (route) => {
    const response = await route.fetch()
    const json = await response.json()
    json.result.links = []
    json.result.sources = {}
    await route.fulfill({ response, json })
  })
  await page.goto('/')
  await page
    .getByLabel('个人密钥', { exact: true })
    .fill('test-key-do-not-send')
  await page.getByRole('button', { name: '反馈体验' }).click()
  const feedback = page.getByRole('dialog')
  const href = await feedback
    .getByRole('link', { name: '在 GitHub 填写' })
    .getAttribute('href')
  expect(decodeURIComponent(href!)).toContain('登录工作区')
  expect(href).not.toContain('test-key-do-not-send')
  await feedback.getByRole('button', { name: '关闭' }).click()
  await login(page, 'test-alice-ov')
  await expect(page.getByText('viking://resources/support')).toBeVisible()
  await expect(
    page.getByText('AGL_HANDBOOK_SYNC', { exact: true }),
  ).toBeVisible()
  for (const width of [1440, 375]) {
    await page.setViewportSize({ width, height: 880 })
    await checkWidth(page)
    await page.screenshot({ path: info.outputPath('setup-' + width + '.png') })
  }
  await page.getByRole('link', { name: '打开共享目录' }).click()
  await page.getByRole('button', { name: '值班手册' }).click()
  await page.getByRole('button', { name: '交接.md' }).click()
  await expect(
    page.getByRole('dialog').getByText('到店自提请带取件码。'),
  ).toBeVisible()
  await checkWidth(page)
  await page.getByRole('button', { name: '关闭' }).click()
  await page.getByRole('button', { name: '上一级' }).click()
  await expect(page.getByRole('button', { name: '值班手册' })).toBeVisible()
  await page.setViewportSize({ width: 1440, height: 880 })
  await page.getByRole('link', { name: '来源管理' }).click()
  await page.getByRole('link', { name: '管理工作区成员' }).click()
  await expect(page.getByRole('heading', { name: '成员权限' })).toBeVisible()
})

test('管理员接入手册和记忆，独立成员仅能查看授权资料', async ({
  page,
  browser,
}, info) => {
  await page.goto('/')
  await expect(page.getByRole('heading', { name: '登录工作区' })).toBeVisible()
  await page.screenshot({ path: info.outputPath('login.png') })
  await login(page, 'test-alice-ov')
  await page.getByRole('button', { name: '接入来源' }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByRole('button', { name: '取消' })).toBeVisible()
  await dialog.getByLabel('已授权连接').selectOption('handbook')
  await expect(dialog.getByText('viking://resources/support')).toBeVisible()
  const next = dialog.getByRole('button', { name: '下一步' })
  await next.click()
  await dialog.getByLabel('可读数据集').selectOption('policies')
  await next.click()
  await dialog.getByRole('button', { name: '上一步' }).click()
  await expect(dialog.getByLabel('可读数据集')).toHaveValue('policies')
  await dialog.getByLabel('保留方式').selectOption('sealed')
  await next.click()
  const agent = dialog.getByLabel('Agent 代号')
  await agent.fill('support')
  await agent.press('Enter')
  await agent.fill('after-sales')
  await agent.press('Enter')
  await dialog
    .getByLabel('bob 的读取凭据')
    .selectOption('AGL_HANDBOOK_READ_BOB')
  await dialog.getByRole('button', { name: '使用我的读取凭据' }).click()
  await expect(dialog.getByLabel('alice 的读取凭据')).toHaveValue(
    'AGL_HANDBOOK_READ_ALICE',
  )
  await next.click()
  await expect(dialog.getByText('support · after-sales')).toBeVisible()
  await expect(dialog.getByText('alice · bob')).toBeVisible()
  await page.screenshot({ path: info.outputPath('add-source.png') })
  await dialog.getByRole('button', { name: '接入并同步' }).click()
  const handbook = page.getByRole('button', { name: /handbook.*RAGFlow/ })
  await expect(handbook).toContainText('运行中')
  await expect(page.getByText('已接收 1 条记录')).toBeVisible()
  await page.getByRole('link', { name: 'Agent 关联' }).click()
  await page.getByRole('button', { name: '接入来源' }).click()
  await next.click()
  await dialog.getByLabel('记忆所属用户 ID').fill('customer')
  await dialog.getByLabel('保留方式').selectOption('sealed')
  await next.click()
  await agent.fill('support')
  await dialog
    .getByLabel('alice 的读取凭据')
    .selectOption('AGL_MEMORY_READ_ALICE')
  await next.click()
  await dialog.getByRole('button', { name: '接入并同步' }).click()
  await expect(
    page.getByRole('button', { name: /memory.*Mem0/ }),
  ).toContainText('运行中')
  await expect(
    page.getByText('已接入来源，正在接收授权范围内的资料'),
  ).toHaveCount(0)
  for (const width of [1440, 1024, 768, 375]) {
    await page.setViewportSize({ width, height: 940 })
    await checkWidth(page)
    await page.screenshot({
      path: info.outputPath('sources-' + width + '.png'),
      fullPage: true,
    })
  }
  await page.setViewportSize({ width: 1440, height: 940 })
  await page.getByRole('link', { name: 'Agent 关联' }).click()
  await expect(page.getByText('after-sales', { exact: true })).toBeVisible()
  await page.getByRole('link', { name: '成员权限' }).click()
  await expect(page.getByText('OpenViking · bob-ov')).toBeVisible()
  const reader = await browser.newPage({
    viewport: { width: 375, height: 812 },
  })
  await mockClipboard(reader)
  await reader.goto('/')
  await login(reader, 'test-bob-ov')
  await expect(
    reader.getByRole('heading', { name: '上下文目录' }),
  ).toBeVisible()
  await reader.getByRole('button', { name: '展开导航' }).click()
  await expect(reader.getByRole('link', { name: '来源管理' })).toHaveCount(0)
  await reader.getByRole('button', { name: '展开导航' }).click()
  await reader.getByLabel('Agent', { exact: true }).selectOption('after-sales')
  await reader.getByLabel('来源', { exact: true }).selectOption('handbook')
  const scoped = reader.waitForRequest(
    (request) => new URL(request.url()).pathname === '/api/v1/inbox',
  )
  await reader.getByRole('button', { name: '刷新目录' }).click()
  const filters = new URL((await scoped).url()).searchParams
  expect(filters.get('source')).toBe('handbook')
  expect(filters.get('agent')).toBe('after-sales')
  await expect(reader.getByLabel('Agent', { exact: true })).toHaveValue(
    'after-sales',
  )
  await expect(reader.getByText('memory', { exact: true })).toHaveCount(0)
  await reader.getByPlaceholder('搜索名称、编号、类型或来源').fill('政策')
  await reader.getByRole('button', { name: /政策.*handbook/ }).click()
  await expect(
    reader.getByText('收到商品后十四天内可以申请退货。'),
  ).toBeVisible()
  await checkWidth(reader)
  await reader.screenshot({ path: info.outputPath('detail-mobile.png') })
  await reader.getByRole('button', { name: '复制资料链接' }).click()
  const link = new URL(
    (await reader.locator('body').getAttribute('data-copied'))!,
  )
  expect(link.origin).toBe(new URL(reader.url()).origin)
  expect(link.pathname + link.search).toBe('/')
  expect(link.hash).toBe(
    '#catalog?source=handbook&key=document%3Areturns-policy&version=1',
  )
  await reader.getByRole('button', { name: '交给 Agent' }).click()
  const handoff = reader.getByRole('dialog')
  await expect(
    handoff.getByRole('heading', { name: '交给 Agent' }),
  ).toBeVisible()
  const pendingDownload = reader.waitForEvent('download')
  await handoff.getByRole('button', { name: '下载 Markdown' }).click()
  const file = await pendingDownload
  const packet = await readFile(await file.path(), 'utf8')
  for (const part of [
    'after-sales',
    '政策',
    '第 1 版',
    '/documents/returns-policy',
    '收到商品后十四天内可以申请退货。',
  ])
    expect(packet).toContain(part)
  expect(packet).not.toMatch(/test-bob|AGL_HANDBOOK|customer|memory/)
  await reader.getByRole('button', { name: '关闭' }).click()
  // Opening the reader's link must use the recipient's session without loading unrelated sources.
  const listings: string[] = []
  page.on('request', (request) => {
    if (new URL(request.url()).pathname === '/api/v1/inbox')
      listings.push(request.url())
  })
  await page.goto(link.href)
  await expect(
    dialog.getByText('收到商品后十四天内可以申请退货。'),
  ).toBeVisible()
  expect(listings).toEqual([])
  await page.goto(link.href.replace('version=1', 'version=2'))
  await expect(dialog.getByRole('status')).toHaveText(
    '链接标记为第 2 版，当前显示第 1 版。',
  )
  await dialog.getByRole('button', { name: '关闭' }).click()
  await expect(page.getByRole('heading', { name: '上下文目录' })).toBeVisible()
  await page.getByRole('link', { name: '来源管理' }).click()
  await handbook.click()
  await dialog.getByRole('button', { name: '停用' }).click()
  await dialog.getByRole('button', { name: '确认停用' }).click()
  await expect(dialog.getByText('已停用')).toBeVisible()
  await reader.getByPlaceholder('搜索名称、编号、类型或来源').clear()
  await reader.getByRole('button', { name: '刷新目录' }).click()
  await expect(reader.getByText('暂无可读记录')).toBeVisible()
  await reader.goto(link.href)
  await expect(
    reader.getByRole('dialog').getByText(/无法查看这条记录/),
  ).toBeVisible()
  await expect(
    reader.getByText('收到商品后十四天内可以申请退货。'),
  ).toHaveCount(0)
  await reader.close()
})
