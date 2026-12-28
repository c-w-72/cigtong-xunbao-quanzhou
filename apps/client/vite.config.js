/**
 * 用户端（uni-app，当前按 H5 构建）的 Vite 配置。
 *
 * 职责：挂载 uni 插件、固定开发端口，并把接口与静态资源请求代理到本机后端。
 * 依赖：vite、@dcloudio/vite-plugin-uni，以及本机 5000 端口的后端服务。
 * 被谁依赖：npm run dev:h5 / npm run build:h5 读取本文件；页面代码不直接引用它。
 * 扩展与跨端：代理只在开发服务器生效，生产环境的接口地址由 VITE_API_BASE 决定；
 * 新增后端静态目录时在这里补一条 proxy，否则 H5 开发时会 404。
 */

import fs from 'node:fs'
import { fileURLToPath } from 'node:url'
import { defineConfig } from 'vite'
import uniPlugin from '@dcloudio/vite-plugin-uni'

// 不同安装方式下插件可能导出为函数或 { default }，这里统一取到函数，避免启动时报错。
const uni = typeof uniPlugin === 'function' ? uniPlugin : uniPlugin.default
// 真机需要 HTTPS 才能用摄像头/定位/指南针：设置 HTTPS_KEY/HTTPS_CERT 后开发服务器切到 https
const https =
  process.env.HTTPS_KEY && process.env.HTTPS_CERT
    ? { key: fs.readFileSync(process.env.HTTPS_KEY), cert: fs.readFileSync(process.env.HTTPS_CERT) }
    : undefined
const clientRoot = fileURLToPath(new URL('.', import.meta.url))

// uni-app 的 H5 构建不自动复制根目录 public/；生产构建收尾时把 PWA manifest/sw/图标复制到 dist 根，
// 这样 /manifest.webmanifest、/sw.js 与 /pwa-*.png 才能被浏览器访问。
const copyPwaPlugin = {
  name: 'copy-pwa-public',
  apply: 'build',
  closeBundle() {
    const src = `${clientRoot}public`
    const out = `${clientRoot}dist/build/h5`
    if (fs.existsSync(src)) fs.cpSync(src, out, { recursive: true, force: true })
  }
}

export default defineConfig({
  plugins: [uni(), copyPwaPlugin],
  server: {
    host: '0.0.0.0',
    // 与管理端 5173 错开，两个前端可以同时启动。
    port: 5174,
    ...(https ? { https } : {}),
    proxy: {
      // 把页面里的相对路径转发到同一个后端，开发时不用处理跨域。
      // 保留浏览器 Host，个人报告分享链接沿用当前 H5 域名与端口
      '/api': { target: 'http://127.0.0.1:5000', changeOrigin: false },
      '/static': { target: 'http://127.0.0.1:5000', changeOrigin: true },
      '/uploads': { target: 'http://127.0.0.1:5000', changeOrigin: true }
    }
  },
  build: {
    rollupOptions: {
      output: {
        // 把 Vue 运行时与 uni 框架拆成独立长缓存 chunk，业务页面仍由 uni-app 按页面懒加载
        manualChunks(id) {
          if (!id.includes('node_modules')) return undefined
          if (id.includes('@dcloudio')) return 'uni-vendor'
          if (id.includes('/vue/') || id.includes('/@vue/') || id.includes('vue-i18n')) return 'vue-vendor'
          return undefined
        }
      }
    }
  }
})
