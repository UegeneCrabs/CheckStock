import { existsSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { defineConfig } from '@playwright/test'

const root = fileURLToPath(new URL('../', import.meta.url))
const frontend = fileURLToPath(new URL('./', import.meta.url))
const venv = fileURLToPath(new URL(
  process.platform === 'win32' ? '../.venv/Scripts/python.exe' : '../.venv/bin/python',
  import.meta.url,
))
const python = process.env.CHECKSTOCK_TEST_PYTHON ?? (existsSync(venv) ? venv : 'python')
const uiPort = Number(process.env.CHECKSTOCK_TEST_UI_PORT ?? 5189)
const backendPort = Number(process.env.CHECKSTOCK_TEST_BACKEND_PORT ?? 18089)
const origin = 'http://localhost:' + uiPort
const backend = 'http://127.0.0.1:' + backendPort
const apiOrigin = 'http://localhost:' + backendPort

export default defineConfig({
  testDir: './tests/e2e',
  outputDir: './node_modules/.tmp/playwright-results-' + uiPort,
  workers: 1,
  use: {
    baseURL: origin,
    channel: process.env.CHECKSTOCK_TEST_CHROME === '1' ? 'chrome' : undefined,
  },
  webServer: [
    {
      command: `"${python}" -m tests.support.feature_toggle_server --port ${backendPort} --ui-origin ${origin} --api-origin ${apiOrigin}`,
      cwd: root,
      url: backend + '/healthz',
      reuseExistingServer: false,
    },
    {
      command: `npm run dev -- --config tests/fixtures/vite.config.ts --port ${uiPort}`,
      cwd: frontend,
      url: origin,
      env: { VITE_YANDEX_CALCULATOR_LIVE: '1', CHECKSTOCK_UI_BACKEND: backend, VITE_CHECKSTOCK_LEGACY_ORIGIN: apiOrigin },
      reuseExistingServer: false,
    },
  ],
})
