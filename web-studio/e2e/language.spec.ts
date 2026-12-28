import { expect, test } from '@playwright/test'
import { pathToFileURL } from 'node:url'
import { resolve } from 'node:path'

const demo = pathToFileURL(resolve('../src/agl/server/sample/index.html')).href

test('English links open a usable sample and switch languages without discarding work', async ({
  page,
  context,
}, info) => {
  await context.setOffline(true)
  await page.goto(demo + '?lang=en')
  await page.getByRole('button', { name: 'Publish revision' }).click()
  await page.getByLabel('Sample user').selectOption('bob')
  await page.getByRole('button', { name: /Returns handbook/ }).click()
  await expect(page.getByRole('dialog').locator('pre')).toContainText('28 days')
  await page.getByRole('button', { name: 'Close' }).click()
  await page.getByRole('link', { name: 'Try your own files' }).click()
  await page.getByLabel('Text', { exact: true }).fill('Original 文本')
  await page.getByRole('button', { name: 'Add to workspace' }).click()
  await page.getByRole('button', { name: '切换为中文' }).click()
  await expect(page.locator('pre')).toHaveText('Original 文本')
  await expect(page.getByRole('heading', { name: '个人工作区' })).toBeVisible()
  await page.getByRole('button', { name: 'Switch to English' }).click()
  await page.getByRole('link', { name: 'Sample workspace' }).click()
  await expect(page.getByLabel('Sample user')).toHaveValue('bob')
  await page.getByLabel('Sample user').selectOption('alice')
  await page.getByRole('button', { name: 'Practice setup' }).click()
  await page.getByRole('button', { name: 'Connect source' }).click()
  await page.getByRole('button', { name: 'Next' }).click()
  await page.getByLabel('Available datasets').selectOption('policies')
  await expect(
    page.getByLabel('Available datasets').locator('option:checked'),
  ).toHaveText('Returns and service handbook · policies')
  await expect(page.getByLabel('Setup steps')).toContainText('Connection')
  await expect(page.getByRole('dialog')).not.toContainText('wizard.')
  await page.setViewportSize({ width: 375, height: 840 })
  await page.screenshot({ path: info.outputPath('english-mobile.png') })
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true)
})

test('English sign-in opens a read-only shared folder', async ({ page }) => {
  await page.goto('/?lang=en#shared')
  await page.getByLabel('Personal key', { exact: true }).fill('test-alice-ov')
  await page.getByRole('button', { name: 'Open workspace' }).click()
  await expect(
    page.getByRole('heading', { name: 'Shared files' }),
  ).toBeVisible()
  await page.getByRole('button', { name: '值班手册' }).click()
  await page.getByRole('button', { name: '交接.md' }).click()
  await expect(
    page.getByRole('dialog').getByText('OpenViking location'),
  ).toBeVisible()
  await expect(page.getByRole('dialog').locator('pre')).toHaveText(
    '到店自提请带取件码。',
  )
})
