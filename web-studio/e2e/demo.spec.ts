import { expect, test } from '@playwright/test'
import { unzipSync, strFromU8 } from 'fflate'
import { readFile } from 'node:fs/promises'
import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'

const sample = pathToFileURL(
  resolve('../src/agl/server/sample/index.html'),
).href

test('离线示例可修订手册、切换身份、撤权并重置', async ({
  page,
  context,
}, info) => {
  const requests: string[] = []
  page.on('request', (req) => {
    if (req.url().startsWith('http')) requests.push(req.url())
  })
  await context.setOffline(true)
  await page.goto(sample)
  await expect(
    page.getByText('示例工作区', { exact: true }).first(),
  ).toBeVisible()
  await expect(page.getByLabel('个人密钥')).toHaveCount(0)
  for (const width of [1440, 1024, 768, 375]) {
    await page.setViewportSize({ width, height: 900 })
    await expect(page.getByRole('button', { name: /发布新版/ })).toBeVisible()
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBeTruthy()
    await page.screenshot({
      path: info.outputPath('demo-' + width + '.png'),
      fullPage: true,
    })
  }
  await page.getByRole('button', { name: /发布新版/ }).click()
  const manual = page.getByRole('button', { name: /退换货手册/ })
  await manual.click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByText(/28 天/)).toBeVisible()
  await expect(dialog.getByText(/support · after-sales/)).toBeVisible()
  await dialog.getByRole('button', { name: '关闭' }).click()
  const role = page.getByLabel('体验身份')
  await role.selectOption('bob')
  await expect(page.getByText('memory', { exact: true })).toHaveCount(0)
  await manual.click()
  await expect(dialog.getByText(/28 天/)).toBeVisible()
  await dialog.getByRole('button', { name: '关闭' }).click()
  await page.setViewportSize({ width: 1440, height: 940 })
  await role.selectOption('alice')
  await page.getByRole('link', { name: '成员权限' }).click()
  await page.getByRole('button', { name: '管理读取权限' }).first().click()
  await dialog.getByLabel('bob 的读取凭据').selectOption('')
  await dialog.getByRole('button', { name: '保存更改' }).click()
  await expect(dialog).toHaveCount(0)
  await role.selectOption('bob')
  await expect(page.getByText('暂无可读记录')).toBeVisible()
  await page.getByRole('button', { name: '重置示例' }).click()
  await expect(page.getByRole('button', { name: /发布新版/ })).toBeEnabled()
  await role.selectOption('bob')
  await manual.click()
  await expect(dialog.getByText(/21 天/)).toBeVisible()
  expect(requests).toEqual([])
})

test('从空白示例接入一个数据集，并保留原场景', async ({ page }, info) => {
  await page.setViewportSize({ width: 375, height: 812 })
  await page.goto(sample)
  await page.getByRole('button', { name: '练习首次接入' }).click()
  await page.getByRole('button', { name: '接入来源' }).click()
  const dialog = page.getByRole('dialog')
  const next = dialog.getByRole('button', { name: '下一步' })
  await next.click()
  await dialog.getByLabel('可读数据集').selectOption('policies')
  await dialog.getByLabel('保留方式').selectOption('sealed')
  await page.screenshot({ path: info.outputPath('pick-mobile.png') })
  await next.click()
  await dialog.getByLabel('Agent 代号').fill('support')
  await dialog
    .getByLabel('alice 的读取凭据')
    .selectOption('AGL_HANDBOOK_READ_ALICE')
  await next.click()
  await expect(dialog.getByText('support', { exact: true })).toBeVisible()
  await dialog.getByRole('button', { name: '接入并同步' }).click()
  await expect(page.getByText('已接收 3 条记录')).toBeVisible()
  await page.getByRole('link', { name: '查看上下文目录' }).click()
  await expect(page.getByRole('button', { name: /退换货手册/ })).toBeVisible()
  await expect(page.getByRole('button', { name: /顾客 1038/ })).toHaveCount(0)
  await page.getByRole('button', { name: '返回示例' }).click()
  await expect(page.getByRole('button', { name: /顾客 1038/ })).toBeVisible()
})

test('生成部署文件时只使用非敏感字段，不发出请求', async ({
  page,
  context,
}, info) => {
  await context.setOffline(true)
  await page.goto(sample)
  await page.getByRole('button', { name: '部署自己的工作区' }).click()
  const dialog = page.getByRole('dialog')
  const endpoint = dialog.getByLabel('OpenViking 地址')
  await endpoint.fill('https://user:pass@openviking.example.org/path')
  await dialog.getByLabel('账号 ID').fill('acme')
  await dialog.getByLabel('管理员用户 ID').fill('operator')
  const generate = dialog.getByRole('button', { name: '生成启动文件' })
  await generate.click()
  await expect(dialog.getByRole('alert')).toBeVisible()
  await endpoint.fill('https://openviking.example.org/')
  await generate.click()
  await page.screenshot({ path: info.outputPath('deploy.png') })
  for (const name of ['studio.env', 'compose.yaml']) {
    const download = page.waitForEvent('download')
    await dialog.getByRole('link', { name, exact: true }).click()
    const file = await download
    expect(file.suggestedFilename()).toBe(name)
    const text = await readFile(await file.path(), 'utf8')
    if (name === 'studio.env')
      expect(text).toBe(
        'AGL_OV_URL=https://openviking.example.org\nAGL_ACCOUNT=acme\nAGL_ADMIN_USER=operator\n',
      )
    else
      expect(text).toBe(
        (await readFile('../deploy/compose.yaml', 'utf8')).replaceAll(
          '\r\n',
          '\n',
        ),
      )
  }
  expect(
    await page.evaluate(() => [localStorage.length, sessionStorage.length]),
  ).toEqual([0, 0])
})

test('没有服务器也可以在离线页面下载不含任何凭据的本机启动包', async ({
  page,
  context,
}) => {
  await context.setOffline(true)
  await page.setViewportSize({ width: 375, height: 812 })
  await page.goto(sample + '#deploy')
  const pending = page.waitForEvent('download')
  await page.getByRole('button', { name: '下载本机共享版' }).click()
  const zip = await pending
  expect(zip.suggestedFilename()).toBe('agl-local.zip')
  const steps = page.getByRole('dialog', { name: '启动本机共享' })
  await expect(steps).toBeVisible()
  await expect(steps.getByText(/Start\.cmd/)).toBeVisible()
  await expect(steps.getByText(/Start\.command/).first()).toBeVisible()
  await expect(
    steps.getByRole('link', { name: '安装 Docker Desktop' }),
  ).toHaveAttribute('href', 'https://docs.docker.com/get-docker/')
  await expect(steps.getByRole('textbox')).toHaveCount(0)
  expect(
    await steps.evaluate((dialog) => dialog.scrollWidth <= dialog.clientWidth),
  ).toBe(true)
  await steps.getByRole('button', { name: '返回部署选项' }).click()
  await expect(
    page.getByPlaceholder('https://openviking.example.org'),
  ).toBeVisible()
  const files = unzipSync(await readFile(await zip.path()))
  const names = [
    'README.md',
    'Start.cmd',
    'Start.command',
    'Stop.cmd',
    'Stop.command',
    'compose.yaml',
  ]
  expect(Object.keys(files).sort()).toEqual(names)
  for (const name of names) {
    expect(strFromU8(files[name]).replaceAll('\r\n', '\n')).toBe(
      (await readFile('../deploy/local/' + name, 'utf8')).replaceAll(
        '\r\n',
        '\n',
      ),
    )
  }
  const compose = strFromU8(files['compose.yaml'])
  expect(compose).toContain('127.0.0.1:8767:8765')
  expect(compose).not.toMatch(/root_api_key|:1933:|:1934:/)
})

test('一次配置 OpenViking 和 RAGFlow，下载的启动包只含空白密钥位', async ({
  page,
  context,
}, info) => {
  await context.setOffline(true)
  await page.goto(sample + '#deploy')
  const dialog = page.getByRole('dialog')
  await dialog.getByLabel('OpenViking 地址').fill('https://ov.example.org')
  await dialog.getByLabel('账号 ID').fill('demo')
  await dialog.getByLabel('管理员用户 ID').fill('support-ov')
  await dialog.getByLabel('同时接入来源').selectOption('ragflow')
  await dialog
    .getByLabel('来源地址')
    .fill('https://ragflow.example.org/api?token=private')
  const generate = dialog.getByRole('button', { name: '生成启动文件' })
  await generate.click()
  await expect(dialog.getByRole('alert')).toContainText('来源')
  await dialog.getByLabel('来源地址').fill('https://ragflow.example.org/')
  await generate.click()
  await page.screenshot({ path: info.outputPath('deploy-source.png') })
  const pending = page.waitForEvent('download')
  await dialog.getByRole('button', { name: '下载启动包 ZIP' }).click()
  const zip = await pending
  const files = unzipSync(await readFile(await zip.path()))
  expect(Object.keys(files).sort()).toEqual([
    'START.txt',
    'compose.yaml',
    'studio.env',
  ])
  expect(strFromU8(files['compose.yaml'])).toBe(
    (await readFile('../deploy/compose.yaml', 'utf8')).replaceAll('\r\n', '\n'),
  )
  expect(strFromU8(files['studio.env'])).toBe(
    [
      'AGL_OV_URL=https://ov.example.org',
      'AGL_ACCOUNT=demo',
      'AGL_ADMIN_USER=support-ov',
      'AGL_COLLECTOR_KEY=',
      'AGL_LINK_HANDBOOK=ragflow https://ragflow.example.org',
      'AGL_HANDBOOK_SYNC=',
      'AGL_HANDBOOK_READ_ADMIN=',
      'AGL_HANDBOOK_ADMIN_READER=AGL_HANDBOOK_READ_ADMIN',
      '',
    ].join('\n'),
  )
  expect(strFromU8(files['START.txt'])).toContain('AGL_COLLECTOR_KEY')
  expect(strFromU8(files['START.txt'])).toContain('docker compose up -d --wait')
  await dialog.getByRole('button', { name: '修改配置' }).click()
  await dialog.getByLabel('同时接入来源').selectOption('mem0')
  await expect(dialog.getByLabel('来源地址')).toHaveValue('')
  await dialog.getByLabel('来源地址').fill('https://memory.example.org')
  await generate.click()
  const settings = dialog.getByRole('link', { name: 'studio.env', exact: true })
  expect(decodeURIComponent((await settings.getAttribute('href'))!)).toContain(
    'AGL_MEMORY_ADMIN_READER=AGL_MEMORY_READ_ADMIN',
  )
})
