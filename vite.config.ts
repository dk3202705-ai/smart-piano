import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { fileURLToPath } from 'node:url'

const backend = process.env.SMART_PIANO_BACKEND ?? 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
  server: {
    port: 5173,
    // One origin for the browser (also for phones on the LAN): /api -> FastAPI.
    proxy: { '/api': { target: backend, changeOrigin: true } },
  },
  preview: { proxy: { '/api': { target: backend, changeOrigin: true } } },
  test: { environment: 'node', include: ['src/**/*.test.ts'] },
})
