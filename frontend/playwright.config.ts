import { defineConfig } from '@playwright/test'
import { randomBytes } from 'node:crypto'

// Share disposable credentials with the temporary Django server and test workers.
for (const role of ['ADMIN', 'EXPERT', 'OFFICER']) {
  process.env['E2E_' + role] ??= randomBytes(24).toString('hex')
}
const python =
  process.env.CASC_PYTHON ||
  (process.platform === 'win32' ? '../.venv/Scripts/python.exe' : '../.venv/bin/python')
export default defineConfig({
  testDir: 'tests/e2e',
  workers: 1,
  timeout: 60000,
  use: {
    baseURL: 'http://127.0.0.1:5188',
    channel: process.env.PW_CHANNEL || (process.platform === 'win32' ? 'msedge' : undefined),
    viewport: { width: 1440, height: 960 },
    screenshot: 'only-on-failure',
  },
  webServer: [
    {
      command: '"' + python + '" tests/e2e/server.py',
      url: 'http://127.0.0.1:8018/healthz',
      timeout: 180000,
      stderr: 'ignore',
    },
    {
      command: 'npm run dev -- --port 5188 --strictPort',
      url: 'http://127.0.0.1:5188',
      env: { CASC_BACKEND: 'http://127.0.0.1:8018' },
    },
  ],
})
