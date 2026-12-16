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
const origin = 'http://localhost:5189'
const backend = 'http://127.0.0.1:18089'

export default defineConfig({
  testDir: './tests/e2e',
  outputDir: './node_modules/.tmp/playwright-results',
  workers: 1,
  use: {
    baseURL: origin,
  },
  webServer: [
    {
      command: `"${python}" -m tests.support.feature_toggle_server --port 18089`,
      cwd: root,
      url: backend + '/healthz',
      env: { CHECKSTOCK_UI_ORIGIN: origin },
      reuseExistingServer: false,
    },
    {
      command: 'npm run dev -- --config tests/fixtures/vite.config.ts',
      cwd: frontend,
      url: origin,
      env: { CHECKSTOCK_UI_BACKEND: backend },
      reuseExistingServer: false,
    },
  ],
})
