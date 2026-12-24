import path from 'node:path'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { loadEnv } from 'vite'
import { defineConfig } from 'vitest/config'
import { VitePWA } from 'vite-plugin-pwa'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const useMocks = env.VITE_USE_MOCKS === 'true'

  return {
    // Dev only: forward API calls to the FastAPI backend on localhost:8000.
    // In production the built app calls VITE_API_URL directly instead.
    server: {
      proxy: {
        '/api': 'http://localhost:8000',
      },
    },
    plugins: [
      react(),
      tailwindcss(),
      VitePWA({
        registerType: 'autoUpdate',
        // MSW and the PWA service worker must not collide in dev with mocks.
        devOptions: { enabled: !useMocks },
        manifest: {
          name: 'Life OS',
          short_name: 'Life OS',
          display: 'standalone',
          // Must match the flat background baked into icon-maskable-512.png
          // and the dominant tone of the app's --bg gradient, so the splash
          // icon composites without a visible square edge.
          background_color: '#0C0D0F',
          theme_color: '#0C0D0F',
          icons: [
            { src: '/icons/icon-192.png', sizes: '192x192', type: 'image/png', purpose: 'any' },
            { src: '/icons/icon-512.png', sizes: '512x512', type: 'image/png', purpose: 'any' },
            {
              src: '/icons/icon-maskable-512.png',
              sizes: '512x512',
              type: 'image/png',
              purpose: 'maskable',
            },
          ],
        },
        workbox: {
          // App shell only in Phase 0: do not runtime-cache API responses.
          globPatterns: ['**/*.{js,css,html,ico,png,svg,woff2}'],
        },
      }),
    ],
    resolve: {
      alias: {
        '@': path.resolve(import.meta.dirname, './src'),
      },
    },
    test: {
      environment: 'jsdom',
      globals: true,
      setupFiles: ['./src/test/setup.ts'],
      include: ['src/**/*.{test,spec}.{ts,tsx}'],
    },
  }
})
