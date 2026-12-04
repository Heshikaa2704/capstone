import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/auth': 'http://127.0.0.1:8000',
      '/devices': 'http://127.0.0.1:8000',
      '/analytics': 'http://127.0.0.1:8000',
      '/alerts': 'http://127.0.0.1:8000',
    },
  },
})
