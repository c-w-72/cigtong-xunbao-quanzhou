/**
 * 用户端应用入口（uni-app + Vue 3）。
 *
 * 职责：创建应用实例，并引入只加载一次的全局样式。
 * 依赖：App.vue（应用外壳）与 styles/global.css（设计变量和基础样式）。
 * 被谁依赖：H5 / 小程序构建的启动入口，由 uni-app 运行时调用这里导出的 createApp。
 * 扩展与跨端：全局插件、全局状态放在这里注册；只使用各端都支持的 API，
 * 平台差异留给页面或工具层用条件编译处理。
 */

import { createSSRApp } from 'vue'
import App from './App.vue'
import './styles/global.css'
import './styles/a11y.css'

function showPwaUpdateBanner(worker) {
  if (typeof document === 'undefined' || document.getElementById('haisi-pwa-update')) return
  const bar = document.createElement('div')
  bar.id = 'haisi-pwa-update'
  bar.style.cssText =
    'position:fixed;left:12px;right:12px;bottom:16px;z-index:99999;display:flex;gap:8px;align-items:center;justify-content:center;flex-wrap:wrap;padding:10px 14px;border-radius:14px;background:#0b3c5d;color:#fff8ea;font:13px -apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif;box-shadow:0 8px 24px rgba(0,0,0,.28)'
  const text = document.createElement('span')
  text.textContent = '发现新版本，是否立即更新？'
  const updateBtn = document.createElement('button')
  updateBtn.textContent = '立即更新'
  updateBtn.style.cssText = 'border:0;border-radius:999px;padding:5px 12px;background:#f4d48f;color:#3f2a12;font-weight:700'
  updateBtn.onclick = () => {
    worker.postMessage({ type: 'SKIP_WAITING' })
    bar.remove()
  }
  const laterBtn = document.createElement('button')
  laterBtn.textContent = '稍后'
  laterBtn.style.cssText = 'border:0;border-radius:999px;padding:5px 10px;background:transparent;color:#d5e8e1'
  laterBtn.onclick = () => bar.remove()
  bar.append(text, updateBtn, laterBtn)
  document.body.appendChild(bar)
}

function setupPwa() {
  if (typeof window === 'undefined') return
  // 微信内置浏览器兼容提示：定位/录音/安装 PWA 可能受限，提供在系统浏览器打开的指引
  if (
    typeof navigator !== 'undefined' &&
    /MicroMessenger/i.test(navigator.userAgent || '') &&
    typeof document !== 'undefined' &&
    !document.getElementById('haisi-wechat-notice')
  ) {
    const notice = document.createElement('div')
    notice.id = 'haisi-wechat-notice'
    notice.style.cssText =
      'position:fixed;left:8px;right:8px;top:8px;z-index:99998;padding:9px 12px;border-radius:12px;background:#fff7e6;border:1px solid #ecd4a6;color:#7a4d12;font:12px/1.55 -apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif;box-shadow:0 4px 14px rgba(0,0,0,.12)'
    notice.textContent =
      '微信内打开可能限制定位、录音或安装到桌面。需要完整体验时，点右上角「…」选择「在浏览器打开」。'
    const close = document.createElement('button')
    close.textContent = '知道了'
    close.style.cssText = 'margin-left:8px;border:0;border-radius:999px;padding:3px 9px;background:#0b3c5d;color:#fff;font-size:11px'
    close.onclick = () => notice.remove()
    notice.appendChild(close)
    const mount = () => document.body && document.body.appendChild(notice)
    if (document.body) mount()
    else window.addEventListener('DOMContentLoaded', mount)
  }
  window.__haisiInstallPrompt = null
  window.addEventListener('beforeinstallprompt', (event) => {
    event.preventDefault()
    window.__haisiInstallPrompt = event
    window.dispatchEvent(new CustomEvent('haisi-pwa-installable'))
  })
  window.addEventListener('appinstalled', () => {
    window.__haisiInstallPrompt = null
    window.__haisiInstalled = true
  })
  // 生产 H5 注册 Service Worker：缓存应用外壳与同源静态资源；开发模式不注册
  if (!('serviceWorker' in navigator) || !import.meta.env || !import.meta.env.PROD) return
  window.addEventListener('load', () => {
    navigator.serviceWorker
      .register('/sw.js')
      .then((registration) => {
        const announce = (worker) => {
          window.__haisiWaitingWorker = worker
          window.__haisiUpdateReady = true
          window.dispatchEvent(new CustomEvent('haisi-pwa-update'))
          showPwaUpdateBanner(worker)
        }
        if (registration.waiting) announce(registration.waiting)
        registration.addEventListener('updatefound', () => {
          const installing = registration.installing
          if (!installing) return
          installing.addEventListener('statechange', () => {
            if (installing.state === 'installed' && navigator.serviceWorker.controller) announce(installing)
          })
        })
        window.setInterval(() => registration.update().catch(() => {}), 60 * 60 * 1000)
      })
      .catch(() => {
        // 浏览器策略禁用 SW 时静默降级，离线研学包（localStorage）仍可用
      })
    let reloading = false
    navigator.serviceWorker.addEventListener('controllerchange', () => {
      if (reloading) return
      reloading = true
      window.location.reload()
    })
  })
}

/**
 * 创建应用实例。uni-app 约定入口导出同名工厂函数，H5 与小程序构建都从这里启动。
 * @returns {{ app: import('vue').App }} 交给 uni-app 运行时挂载的应用实例
 */
export function createApp() {
  setupPwa()
  const app = createSSRApp(App)
  return { app }
}
