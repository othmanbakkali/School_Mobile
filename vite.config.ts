/// <reference types="vitest" />

import vue from '@vitejs/plugin-vue'
import { VitePWA } from 'vite-plugin-pwa'
import path from 'path'
import { defineConfig } from 'vite'

// https://vitejs.dev/config/
export default defineConfig(() => ({
  base: '/',
  plugins: [
    vue(),
    VitePWA({
      registerType: 'prompt',
      workbox: {
        cleanupOutdatedCaches: true,
        clientsClaim: true,
        importScripts: ['/sw-push.js'],
        navigateFallbackDenylist: [/^\/api/, /\.apk$/i, /alibdae_scolaire\.apk/i]
      },
      includeAssets: ['favicon.ico', 'favicon.png', 'apple-touch-icon.png', 'icons/*.webp'],
      manifest: {
        name: 'School Mobile',
        short_name: 'SchoolApp',
        description: 'Application Scolaire Mobile',
        theme_color: '#5c2d54',
        background_color: '#ffffff',
        display: 'standalone',
        orientation: 'portrait',
        icons: [
          {
            src: 'icons/icon-192.webp',
            sizes: '192x192',
            type: 'image/webp'
          },
          {
            src: 'icons/icon-512.webp',
            sizes: '512x512',
            type: 'image/webp'
          },
          {
            src: 'icons/icon-512.webp',
            sizes: '512x512',
            type: 'image/webp',
            purpose: 'any maskable'
          }
        ]
      }
    })
  ],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
  server: {
    proxy: {
      '/api': {
        target: 'http://localhost:3000',
        changeOrigin: true,
      }
    }
  },
  build: {
    emptyOutDir: true,
  },
  test: {
    globals: true,
    environment: 'jsdom'
  }
}))
