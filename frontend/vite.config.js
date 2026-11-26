import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  server: {
    port: 5173,
    allowedHosts: ['.trycloudflare.com'], // lets a Cloudflare quick tunnel share the dev server
    // Send /api requests to the FastAPI backend during development
    proxy: {
      '/api': 'http://127.0.0.1:8000'
    }
  }
})
