import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    host: '0.0.0.0',
    port: 3000,
    allowedHosts: ['test-1.liger-gondola.ts.net', 'healthcare-ai-dev-alb-1580078783.us-east-1.elb.amazonaws.com', 'medai.selucapstone.com'],
    watch: {
      usePolling: true,
    },
  },
})
