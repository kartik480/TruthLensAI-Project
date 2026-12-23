import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // Same-origin proxy, so the API needs no CORS rules.
  server: { port: 5173, strictPort: true, proxy: { '/api': 'http://127.0.0.1:8010' } },
})
