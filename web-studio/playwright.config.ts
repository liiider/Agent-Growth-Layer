import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: 'e2e',
  outputDir: '../data/studio-browser-' + Date.now(),
  workers: 1,
  timeout: 120000,
  expect: { timeout: 20000 },
  use: {
    locale: 'zh-CN',
    baseURL: 'http://127.0.0.1:18864',
    channel: process.env.AGL_BROWSER || undefined,
    viewport: { width: 1440, height: 940 },
    screenshot: 'only-on-failure',
  },
  webServer: {
    cwd: '..',
    command: 'python tests/studio_fixture.py',
    env: { PYTHONPATH: 'src', PYTHONUTF8: '1' },
    url: 'http://127.0.0.1:18864/health',
    timeout: 90000,
    reuseExistingServer: false,
  },
})
