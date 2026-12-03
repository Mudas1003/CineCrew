import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
const proxy = { '/api': { target: process.env.CINECREW_DEV_API_URL || 'http://127.0.0.1:8000', changeOrigin: false } }
export default defineConfig({ plugins: [react()], server: {proxy}, preview: {proxy} })
