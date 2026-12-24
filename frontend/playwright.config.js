import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: './tests',
  use: {
    baseURL: 'http://127.0.0.1:14173',
    channel: process.env.BROWSER_CHANNEL || 'chrome'
  },
  webServer: {
    command: 'npx --no-install vite preview --host 127.0.0.1 --port 14173 --strictPort',
    url: 'http://127.0.0.1:14173',
    reuseExistingServer: false
  }
})
