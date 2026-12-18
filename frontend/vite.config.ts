import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/auth': 'http://127.0.0.1:8000',
      '/ask': 'http://127.0.0.1:8000',
      '/documents': 'http://127.0.0.1:8000',
      '/admin': 'http://127.0.0.1:8000',
      '/eval': 'http://127.0.0.1:8000',
      '/feedback': 'http://127.0.0.1:8000',
      '/health': 'http://127.0.0.1:8000',
      '/metrics': 'http://127.0.0.1:8000',
    },
  },
});
