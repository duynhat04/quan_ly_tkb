import { defineConfig, minimal2023Preset } from '@vite-pwa/assets-generator/config';

// Sinh icon PWA từ public/favicon.svg: pnpm generate-pwa-assets
export default defineConfig({
  preset: minimal2023Preset,
  images: ['public/favicon.svg'],
});
