import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// 默认转发到本机 8000；端口被占用时可用 VITE_API_TARGET 指向其它后端端口
const apiTarget = process.env.VITE_API_TARGET ?? 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [vue()],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: apiTarget,
        changeOrigin: true,
      },
    },
  },
})
