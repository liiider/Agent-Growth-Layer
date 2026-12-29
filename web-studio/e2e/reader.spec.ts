import { expect, test } from '@playwright/test'
import type { Page } from '@playwright/test'
import { readFile } from 'node:fs/promises'

const title = '值班 + 交接.md'
const uri = 'viking://resources/shared/' + title
const token = 'x'.repeat(43)
const version = 'abcd'.repeat(16)

test('本机负责人就地准备来源，重开后仍能使用原文件与邀请', async ({ page }) => {
  let configured = false
  await page.route('**/api/v1/**', async (route) => {
    const path = new URL(route.request().url()).pathname.slice(
      '/api/v1/'.length,
    )
    let result: unknown
    if (path === 'profile') result = { local: true }
    else if (path === 'session')
      result = {
        workspace: 'local',
        member: 'owner',
        admin: true,
        local: true,
        sources: configured,
      }
    else if (path === 'shared/list')
      result = { items: [{ path: title, type: 'file' }], next_offset: null }
    else if (path === 'admin/workspace' && configured)
      result = {
        local: true,
        links: [{ name: 'handbook', kind: 'ragflow' }],
        collector_ready: true,
        sources: {},
        members: { owner: 'owner' },
        directory: 'viking://resources/shared',
      }
    else throw new Error('Unexpected request ' + path)
    await route.fulfill({ json: { status: 'ok', result } })
  })
  await page.goto('/')
  await page.getByRole('button', { name: '连接已有来源' }).click()
  const dialog = page.getByRole('dialog')
  const address = dialog.getByLabel('来源服务地址')
  await address.fill('https://user:secret@company.example.org/')
  const button = dialog.getByRole('button', { name: /sources.env/ })
  await expect(button).toBeDisabled()
  await address.fill('https://kb.example.org/')
  const pending = page.waitForEvent('download')
  await button.click()
  const file = await pending
  expect(file.suggestedFilename()).toBe('sources.env')
  const settings = await readFile(await file.path(), 'utf8')
  expect(settings).toContain('AGL_LINK_HANDBOOK=ragflow https://kb.example.org')
  expect(settings).toContain('AGL_HANDBOOK_SYNC=\n')
  expect(settings).not.toMatch(/COLLECTOR|secret|交接/)
  configured = true
  await page.reload()
  await expect(page.getByRole('button', { name: title })).toBeVisible()
  await expect(page.getByRole('link', { name: '成员权限' })).toHaveCount(0)
  await page.getByRole('link', { name: '来源管理' }).click()
  await expect(page.getByRole('button', { name: '接入来源' })).toBeVisible()
  await page.getByRole('link', { name: '打开共享目录' }).click()
  await expect(page.getByRole('button', { name: '邀请读者' })).toBeVisible()
})

async function mockClipboard(page: Page) {
  await page.addInitScript(() => {
    Object.defineProperty(navigator, 'clipboard', {
      value: {
        async writeText(text: string) {
          document.body.dataset.copied = text
        },
      },
    })
  })
}

test('新读者接受邀请后直达资料，旧链接读取新版，交接不含登录链接', async ({
  page,
}) => {
  let joined = false
  const opened: string[] = []
  await mockClipboard(page)
  await page.route('**/api/v1/**', async (route) => {
    const request = route.request()
    const path = new URL(request.url()).pathname.slice('/api/v1/'.length)
    const identity = {
      member: 'sam',
      admin: false,
      local: true,
      server: 'v0.6.0',
    }
    let result: unknown
    if (path === 'profile') result = { local: true }
    else if (path === 'local/join') {
      expect(request.postDataJSON().token).toBe(token)
      joined = true
      result = identity
    } else if (!joined) {
      return route.fulfill({
        status: 401,
        json: { status: 'error', error: { code: 'credentials' } },
      })
    } else if (path === 'session') result = identity
    else if (path === 'shared/list') {
      result = {
        directory: 'viking://resources/shared',
        items: [{ path: '其他资料.txt', type: 'file' }],
        next_offset: null,
      }
    } else if (path === 'shared/open') {
      opened.push(request.postDataJSON().path)
      result = { uri, content: '周五交班时核对取件码。', sha256: version }
    } else throw new Error('Unexpected route ' + path)
    await route.fulfill({ json: { status: 'ok', result } })
  })
  const fragment = new URLSearchParams({
    join: token,
    file: title,
    version: '111122223333',
  })
  await page.goto('/#' + fragment)
  await expect(
    page.getByRole('button', { name: '接受邀请并登录' }),
  ).toBeVisible()
  expect(page.url()).not.toContain(token)
  expect(opened).toHaveLength(0)
  await page.getByRole('button', { name: '接受邀请并登录' }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.locator('pre')).toHaveText('周五交班时核对取件码。')
  await expect(dialog.getByRole('status')).toContainText('已有新版')
  expect(opened).toEqual([title])
  await expect(dialog.getByRole('button', { name: '编辑正文' })).toHaveCount(0)
  await dialog.getByRole('button', { name: '复制文件链接' }).click()
  const copied = await page.locator('body').getAttribute('data-copied')
  expect(copied).toBeTruthy()
  const fields = new URLSearchParams(new URL(copied!).hash.slice(1))
  expect(fields.get('file')).toBe(title)
  expect(fields.get('version')).toBe(version.slice(0, 12))
  expect(fields.has('join') || fields.has('open')).toBe(false)
  await page.setViewportSize({ width: 390, height: 844 })
  await dialog.getByRole('button', { name: '交给 Agent' }).click()
  await dialog.getByLabel('希望 Agent 做什么').fill('整理交接清单')
  await dialog.getByRole('button', { name: '复制交接内容' }).click()
  const handoff = await page.locator('body').getAttribute('data-copied')
  expect(handoff).toContain(uri)
  expect(handoff).toContain('整理交接清单')
  expect(handoff).toContain(version.slice(0, 12))
  expect(handoff).toContain('周五交班时核对取件码。')
  expect(handoff).not.toContain('其他资料.txt')
  expect(handoff).not.toContain(token)
  expect(
    await dialog.evaluate((node) => node.scrollWidth <= node.clientWidth),
  ).toBe(true)
})

test('负责人能一次复制带文件、使用说明和授权范围的私信', async ({ page }) => {
  const address = 'https://team.example.org'
  await mockClipboard(page)
  await page.route('**/api/v1/**', async (route) => {
    const request = route.request()
    const path = new URL(request.url()).pathname.slice('/api/v1/'.length)
    let result: unknown
    if (path === 'profile') result = { local: true }
    else if (path === 'session')
      result = { member: 'owner', admin: true, local: true, server: 'v0.6.0' }
    else if (path === 'shared/list')
      result = {
        directory: 'viking://resources/shared',
        items: [{ path: title, type: 'file' }],
        next_offset: null,
      }
    else if (path === 'shared/open')
      result = {
        uri,
        content: '本次交接正文请勿自动外发。',
        sha256: version,
        reader_site: address,
      }
    else if (path === 'local/readers')
      result = { readers: [], pending: [], revision: '1', site: address }
    else if (path === 'local/invite') {
      expect(request.postDataJSON()).toEqual({ user: 'chen', site: address })
      result = { token, expires_in: 900, site: address }
    } else throw new Error('Unexpected request ' + path)
    await route.fulfill({ json: { status: 'ok', result } })
  })
  await page.goto('/')
  await page.getByRole('button', { name: title }).click()
  const dialog = page.getByRole('dialog')
  await dialog.getByRole('button', { name: '邀请读者' }).click()
  await dialog.getByLabel('读者用户名').fill('chen')
  await dialog.getByRole('button', { name: '生成邀请链接' }).click()
  const link = await dialog.getByLabel('一次性登录链接').inputValue()
  expect(new URL(link).origin).toBe(address)
  const params = new URLSearchParams(new URL(link).hash.slice(1))
  expect(params.get('join')).toBe(token)
  expect(params.get('file')).toBe(title)
  expect(params.get('version')).toBe(version.slice(0, 12))
  await dialog.getByRole('button', { name: '复制邀请说明和链接' }).click()
  const note = await page.locator('body').getAttribute('data-copied')
  for (const part of ['chen', title, '15 分钟', '所有文件', link])
    expect(note).toContain(part)
  expect(note).not.toContain('本次交接正文')
  await dialog.getByRole('button', { name: '复制链接', exact: true }).click()
  expect(await page.locator('body').getAttribute('data-copied')).toBe(link)
})

test('个人工作区进入共享目录时只提交选中资料的最新版', async ({ page }) => {
  const requests: string[] = []
  const save: unknown[] = []
  await page.route('**/api/v1/**', async (route) => {
    const req = route.request()
    requests.push(req.postData() ?? '')
    const path = new URL(req.url()).pathname.slice('/api/v1/'.length)
    let result: unknown
    if (path === 'profile') result = { local: true }
    else if (path === 'session')
      result = { member: 'lin', admin: true, local: true, server: 'v0.6.0' }
    else if (path === 'shared/list')
      result = {
        directory: 'viking://resources/shared',
        items: [],
        next_offset: null,
      }
    else if (path === 'local/readers')
      result = { readers: ['chen'], pending: [], revision: 'current', site: '' }
    else if (path === 'local/publish') {
      save.push(req.postDataJSON())
      result = { path: title, sha256: version, status: 'created' }
    } else throw new Error('Unexpected request ' + path)
    await route.fulfill({ json: { status: 'ok', result } })
  })
  await page.setViewportSize({ width: 375, height: 812 })
  await page.goto('/')
  const picker = page.getByLabel('选择共享资料')
  const file = (records: unknown[]) => ({
    name: 'personal.agl.json',
    mimeType: 'application/json',
    buffer: Buffer.from(JSON.stringify({ format: 'agl-personal/1', records })),
  })
  await picker.setInputFiles(file([{}]))
  await expect(page.getByText(/无法打开工作区文件/)).toBeVisible()
  const pack = file([
    {
      source: 'note',
      title: '私人笔记',
      agents: [],
      history: [{ received: 1, text: '其他正文' }],
    },
    {
      source: 'file',
      title,
      agents: ['private-bot'],
      prepared: ['private-bot'],
      history: [
        { received: 1, text: '旧版正文' },
        { received: 2, text: '选中正文' },
      ],
    },
  ])
  await picker.setInputFiles(pack)
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByRole('button', { name: title })).toBeVisible()
  await expect(dialog.getByText('旧版正文')).toHaveCount(0)
  await dialog.getByRole('button', { name: title }).click()
  await expect(page.getByLabel('共享文件名')).toHaveValue(title)
  await expect(page.getByLabel('共享正文')).toHaveValue('选中正文')
  await expect(page.getByText(/你和这些成员.*chen/)).toBeVisible()
  expect(requests.join('')).not.toContain('选中正文')
  await page.getByRole('button', { name: '发布到共享目录' }).click()
  await expect(page.getByRole('button', { name: '邀请读者查阅' })).toBeVisible()
  expect(save).toEqual([
    { name: title, content: '选中正文', revision: 'current' },
  ])
  for (const term of [
    '私人笔记',
    '其他正文',
    '旧版正文',
    'private-bot',
    'personal.agl.json',
  ]) {
    expect(requests.join('')).not.toContain(term)
  }
})
