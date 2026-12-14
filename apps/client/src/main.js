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

/**
 * 创建应用实例。uni-app 约定入口导出同名工厂函数，H5 与小程序构建都从这里启动。
 * @returns {{ app: import('vue').App }} 交给 uni-app 运行时挂载的应用实例
 */
export function createApp() {
  const app = createSSRApp(App)
  return { app }
}
