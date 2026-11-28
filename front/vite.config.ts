/// <reference types="vitest/config" />
// Configuração do Vite (servidor de desenvolvimento e build) e do vitest para o chat do template.
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

const API_ORIGIN = 'http://localhost:8000' // uvicorn in dev

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    proxy: {
      // O SSE passa pelo proxy; os caminhos são os mesmos da produção (mesma origem).
      '/api': { target: API_ORIGIN, changeOrigin: true },
      '/health': { target: API_ORIGIN, changeOrigin: true },
    },
  },
  build: {
    // A saída padrão é dist/. A biblioteca do mapa vai num pedaço próprio, carregado sob demanda,
    // então um pedaço grande ali é esperado; o aviso só sai acima de 1200 KB.
    chunkSizeWarningLimit: 1200,
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    css: false,
  },
})
