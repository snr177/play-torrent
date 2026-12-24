import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// Dev: `npm run dev` serves the UI on :5173 and forwards API calls to the Python server
// (start it with `venv/bin/python run.py --dev`). Production: `npm run build`, served by FastAPI.
const backend = 'http://127.0.0.1:8765'

export default defineConfig({
  plugins: [react()],
  server: {
    host: '127.0.0.1',
    proxy: {
      '/api/ws': { target: backend.replace('http', 'ws'), ws: true },
      '/api': backend,
      '/stream': backend,
      '/compat': backend,
      '/media': backend,
    },
  },
})
