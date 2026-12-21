import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

// The browser only ever talks to /api on its own origin; Vite proxies it to Flask, so the session cookie is same-origin.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { port: 5175, proxy: { '/api': 'http://localhost:5000' } },
  test: { environment: 'jsdom', globals: true, setupFiles: ['./src/test/setup.ts'], css: false },
});
