/**
 * Vite Config.
 *
 * Frontend module used by Nutify React UI flows and state management.
 */

import { fileURLToPath } from 'node:url'

import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig(({ mode }) => ({
  plugins: [react({ jsxImportSource: '@nutify/i18n' }), tailwindcss()],
  resolve: {
    alias: { '@nutify/i18n': fileURLToPath(new URL('./src/i18n', import.meta.url)) },
  },
  base: mode === 'development' ? '/' : '/frontend-dist/',
  build: {
    outDir: 'dist',
    emptyOutDir: true,
    sourcemap: true,
  },
  server: {
    host: '0.0.0.0',
    port: 5173,
  },
}))
