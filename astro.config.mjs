// @ts-check
import { defineConfig } from 'astro/config';
import sitemap from '@astrojs/sitemap';
import react from '@astrojs/react';

export default defineConfig({
  site: 'https://puntanortedeptos.com',
  integrations: [
    react(),
    // el panel interno no va al sitemap
    sitemap({ filter: (page) => !page.includes('/admin') }),
  ],
  // Solo para desarrollo (npm run dev): manda /api/admin al backend del CRM.
  // En el VPS eso lo hace nginx; no afecta el build.
  vite: {
    server: {
      proxy: { '/api/admin': 'http://127.0.0.1:8091' },
    },
  },
});
