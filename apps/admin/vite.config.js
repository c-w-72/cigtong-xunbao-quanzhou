/**
 * 管理端 Vite 配置。
 *
 * 职责：启动开发服务器（默认 5173），把需要后端提供的路径转发到 5000，并声明构建产物目录与 base。
 * 依赖：vite、@vitejs/plugin-vue。
 * 被谁依赖：npm run dev:admin / build:admin 读取本文件；src 下的代码不直接引用它。
 *
 * 扩展注意：
 * - 后端换端口时三处 target 一起改，并确认 src/utils/request.js 的 VITE_API_BASE 仍指向 /api。
 * - 代理只在开发环境生效，生产部署要由静态服务器或网关做同样的转发。
 * - 这里不做 rewrite，前端请求的路径就是后端看到的路径，改前缀会同时影响契约常量。
 */
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  // 子路径部署（如 /admin/）时用 VITE_ADMIN_BASE=/admin/ 构建；默认根路径与开发期一致。
  base: process.env.VITE_ADMIN_BASE || '/',
  plugins: [vue()],
  server: {
    port: 5173,
    // 接口、后端静态资源、上传文件同源转发，页面里可以继续用相对路径
    proxy: {
      // 保留浏览器 Host，让后端的分享链接使用当前访问域名（如 localhost:5173），经同源代理即可打开
      '/api': { target: 'http://127.0.0.1:5000', changeOrigin: false },
      '/static': { target: 'http://127.0.0.1:5000', changeOrigin: true },
      '/uploads': { target: 'http://127.0.0.1:5000', changeOrigin: true }
    }
  },
  build: {
    outDir: 'dist',
    sourcemap: false,
    rollupOptions: {
      output: {
        // Element Plus 与基础框架分开缓存；任务/点位等页面已由路由懒加载按需加载
        manualChunks(id) {
          if (!id.includes('node_modules')) return undefined
          if (id.includes('element-plus')) return 'element-plus'
          if (id.includes('/vue/') || id.includes('/@vue/') || id.includes('vue-router') || id.includes('pinia')) return 'vue-vendor'
          return undefined
        }
      }
    }
  }
})
