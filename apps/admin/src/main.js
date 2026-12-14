/**
 * 管理端入口。
 *
 * 职责：创建应用，装配 Pinia、Vue Router、Element Plus（中文语言包），
 * 并把 request.js 的 401 回调接到“清登录态 + 回登录页”上。
 * 依赖：App.vue、router/index.js、stores/auth.js、utils/request.js、styles/index.css。
 * 被谁依赖：index.html 通过 /src/main.js 加载。
 *
 * 扩展注意：插件注册顺序基本固定，Pinia 必须在任何 store 使用之前装好；
 * 需要全局组件或全局指令时加在这里，不要让业务代码各自 import Element Plus 组件。
 */
import { createApp } from 'vue'
import { createPinia } from 'pinia'
import ElementPlus from 'element-plus'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import 'element-plus/dist/index.css'

import App from './App.vue'
import router from './router'
import { useAuthStore } from './stores/auth'
import { setUnauthorizedHandler } from './utils/request'
import './styles/index.css'

const app = createApp(App)
const pinia = createPinia()

app.use(pinia)

// 401 回调可能在任意请求里触发，此时不在组件 setup 中，
// 所以要显式把 pinia 实例传给 useAuthStore，不能用“当前活跃实例”。
setUnauthorizedHandler(() => {
  const auth = useAuthStore(pinia)
  auth.clearAuth()
  // 已经在登录页就不再跳，避免守卫和拦截器互相触发。
  const current = router.currentRoute.value
  if (current.name !== 'login') {
    // 带上 redirect，用户重新登录后能回到被踢出的位置。
    router.replace({ name: 'login', query: { redirect: current.fullPath } })
  }
})

app.use(router)
app.use(ElementPlus, { locale: zhCn })
app.mount('#app')
