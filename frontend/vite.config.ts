import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { defineConfig, loadEnv } from 'vite';
import { VitePWA } from 'vite-plugin-pwa';

// Cổng lấy từ file .env ở thư mục gốc dự án (dùng chung với backend)
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, '..', '');
  const backendPort = env.BACKEND_PORT || '8000';
  const frontendPort = Number(env.FRONTEND_PORT || 5173);
  // Dùng 127.0.0.1 thay vì localhost: Node có thể phân giải localhost thành ::1 (IPv6)
  const backendUrl = `http://127.0.0.1:${backendPort}`;

  return {
    envDir: '..',
    plugins: [
      react(),
      tailwindcss(),
      VitePWA({
        registerType: 'autoUpdate',
        includeAssets: ['favicon.svg', 'favicon.ico', 'apple-touch-icon-180x180.png'],
        manifest: {
          name: 'Thời khóa biểu – Trường TH&THCS Điềm He',
          short_name: 'TKB Điềm He',
          description: 'Tra cứu và quản lý thời khóa biểu Trường TH&THCS Điềm He',
          lang: 'vi',
          start_url: '/',
          scope: '/',
          display: 'standalone',
          background_color: '#ffffff',
          theme_color: '#1d4ed8',
          icons: [
            { src: 'pwa-64x64.png', sizes: '64x64', type: 'image/png' },
            { src: 'pwa-192x192.png', sizes: '192x192', type: 'image/png' },
            { src: 'pwa-512x512.png', sizes: '512x512', type: 'image/png' },
            {
              src: 'maskable-icon-512x512.png',
              sizes: '512x512',
              type: 'image/png',
              purpose: 'maskable',
            },
          ],
        },
        workbox: {
          // Không để service worker trả trang HTML thay cho API
          navigateFallbackDenylist: [/^\/api/, /^\/health/],
          // TKB công khai của lớp: luôn hỏi máy chủ trước, mất mạng thì dùng bản đã lưu
          runtimeCaching: [
            {
              urlPattern: ({ url }) => url.pathname.startsWith('/api/public/'),
              handler: 'NetworkFirst',
              options: {
                cacheName: 'tkb-public',
                networkTimeoutSeconds: 5,
                expiration: { maxEntries: 20, maxAgeSeconds: 60 * 60 * 24 * 30 },
                cacheableResponse: { statuses: [200] },
              },
            },
          ],
        },
        devOptions: { enabled: false },
      }),
    ],
    server: {
      port: frontendPort,
      strictPort: true,
      proxy: {
        '/api': backendUrl,
        '/health': backendUrl,
      },
    },
  };
});
