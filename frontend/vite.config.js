import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

const api = process.env.API_PROXY_TARGET || 'http://127.0.0.1:18080'

export default defineConfig({
  plugins: [vue()],
  server: {
    host: '127.0.0.1',
    proxy: { '/api': api, '/health': api },
    // Docker Desktop na Windows może nie przekazywać zdarzeń systemu plików.
    watch: process.env.API_PROXY_TARGET ? { usePolling: true, interval: 300 } : undefined
  }
})
