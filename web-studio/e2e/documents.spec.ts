import { expect, test } from '@playwright/test'
import { strToU8, zipSync } from 'fflate'
import { readFile } from 'node:fs/promises'
import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'

const studio = pathToFileURL(
  resolve('../src/agl/server/sample/index.html'),
).href

function file(name: string, data: string | Uint8Array) {
  return {
    name,
    mimeType: 'application/octet-stream',
    buffer: Buffer.from(typeof data === 'string' ? strToU8(data) : data),
  }
}

function word(text: string) {
  return file(
    '值班.docx',
    zipSync({
      'word/document.xml': strToU8(`<?xml version="1.0" encoding="UTF-8"?>
    <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
      <w:body>
        <w:p><w:r><w:t>交班</w:t></w:r><w:r><w:t>清单</w:t></w:r></w:p>
        <w:p><w:del><w:r><w:delText>已撤销</w:delText></w:r></w:del>
          <w:r><w:t>${text}</w:t></w:r>
          <w:r><w:rPr><w:vanish/></w:rPr><w:t>隐藏批注</w:t></w:r>
        </w:p>
        <w:tbl><w:tr><w:tc><w:p><w:r><w:t>早班</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>九点</w:t></w:r></w:p></w:tc></w:tr></w:tbl>
      </w:body>
    </w:document>`),
      'word/comments.xml': strToU8('不应导入的批注'),
      'word/_rels/document.xml.rels': strToU8(
        '<Relationships><Relationship Target="https://invalid.example/image" TargetMode="External"/></Relationships>',
      ),
    }),
  )
}

test('离线导入 Word 与 CSV，表格和修订可直接用于交接', async ({
  page,
  context,
}) => {
  await context.setOffline(true)
  await page.goto(studio + '#try')
  const picker = page.getByLabel('选择本地资料')
  await picker.setInputFiles([
    word('值班前看手册'),
    file('排班.csv', '\uFEFF班次,人员\r\n早班,"小王,小吴"\r\n晚班,=1+1'),
  ])
  const content = page.locator('article > pre')
  await expect(content).toContainText('交班清单')
  const body = await content.textContent()
  expect(body).toContain('早班\t九点')
  expect(body).not.toMatch(/已撤销|批注|https:/)
  await picker.setInputFiles(word('值班前看手册并签字'))
  await expect(page.getByLabel('查阅版本')).toHaveValue('2')
  await page.getByRole('button', { name: '交给 Agent' }).click()
  const download = page.waitForEvent('download')
  const dialog = page.getByRole('dialog')
  await dialog.getByRole('button', { name: '下载 Markdown' }).click()
  const text = await readFile(await (await download).path(), 'utf8')
  expect(text).toContain('值班.docx')
  expect(text).toContain('签字')
  expect(text).not.toMatch(/小王|已撤销|批注/)
  await dialog.getByRole('button', { name: '关闭' }).click()
  await page.getByRole('button', { name: /排班.csv/ }).click()
  await expect(content).toContainText('早班,"小王,小吴"')
  await expect(content).toContainText('晚班,=1+1')
})

test('中英文 PDF 提取全部页面文字，浏览器离线且没有外部请求', async ({
  page,
  context,
}, info) => {
  const requests: string[] = []
  page.on('request', (r) => {
    if (/^https?:/.test(r.url())) requests.push(r.url())
  })
  await context.setOffline(true)
  await page.setContent(
    '<h1>Service desk</h1><p>Bring your pickup code.</p><p style="page-break-before:always">Pickup expires · 订单保留五天</p>',
  )
  const handout = await page.pdf()
  await page.goto(studio + '?lang=en#try')
  const picker = page.getByLabel('Choose local files')
  await picker.setInputFiles(file('Pickup.PDF', handout))
  const content = page.locator('article > pre')
  await expect(content).toContainText('Bring your pickup code.')
  await page.getByRole('searchbox').fill('Pickup expires')
  await expect(content.locator('mark')).toHaveText('Pickup expires')
  await page.screenshot({ path: info.outputPath('pdf.png'), fullPage: true })
  await page.getByRole('searchbox').clear()
  await picker.setInputFiles(file('Pickup.PDF', handout))
  await expect(page.getByRole('status')).toContainText('Unchanged')
  await expect(page.getByLabel('View version')).toHaveValue('1')
  expect(requests).toEqual([])
})

test('无文本的 PDF 和无效的 Word 不会覆盖已有版本', async ({ page }) => {
  await page.setContent(
    '<svg width="96" height="64"><circle cx="30" cy="30" r="20"/></svg>',
  )
  const blank = await page.pdf()
  await page.goto(studio + '#try')
  const picker = page.getByLabel('选择本地资料')
  await picker.setInputFiles(word('开始工作'))
  const alert = page.getByRole('alert')
  await picker.setInputFiles(
    file(
      '值班.docx',
      zipSync({ 'word/document.xml': strToU8('<!DOCTYPE doc><doc/>') }),
    ),
  )
  await expect(alert).toContainText('Word')
  await picker.setInputFiles(word('未完成的修订</w:p>'))
  await expect(alert).toContainText('Word')
  await picker.setInputFiles(file('图片.pdf', blank))
  await expect(alert).toContainText('扫描')
  await expect(page.locator('article > pre')).toContainText('开始工作')
  await expect(page.getByLabel('查阅版本')).toHaveValue('1')
})
