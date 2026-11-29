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
  vite: {
    // El build y el dev server usarían la misma carpeta de caché, así que
    // compilar con "npm run dev" abierto le pisa las dependencias al dev y
    // el panel revienta con "jsxDEV is not a function". Con cachés separadas
    // cada uno va por su lado.
    cacheDir: process.argv.includes('build')
      ? 'node_modules/.vite-build'
      : 'node_modules/.vite',

    // Solo para desarrollo (npm run dev): manda /api/admin al backend del CRM.
    // En el VPS eso lo hace nginx; no afecta el build.
    server: {
      proxy: { '/api/admin': 'http://127.0.0.1:8091' },
    },
  },
});
