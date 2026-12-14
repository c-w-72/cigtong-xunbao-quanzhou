/**
 * 登录状态 store。
 *
 * 职责：持有 token 与管理员信息，提供登录、拉取资料、改密、退出、清理会话；
 * 同时把这两项同步到 localStorage，刷新页面后还能恢复。
 * 依赖：api/index.js 的四个请求函数、utils/request.js 的两个存储键。
 * 被谁依赖：router 守卫、main.js 的 401 回调、AdminLayout、登录页、403/404。
 *
 * 扩展注意：token 的读写只有本文件与 request.js 两处，新页面不要自己碰 localStorage；
 * 需要角色等额外字段时，先确认后端 /admin/me 返回它，再在这里消费。
 */
import { defineStore } from 'pinia'
import {
  changePassword as changePasswordApi,
  fetchMe as fetchMeApi,
  login as loginApi,
  logout as logoutApi
} from '../api'
import { ADMIN_KEY, TOKEN_KEY } from '../utils/request'

/**
 * 读取缓存的 admin 资料。
 * localStorage 可能是旧版本残留或被手工改坏，解析失败按“没有资料”处理，
 * 让守卫走一次 /admin/me，而不是在启动时抛异常白屏。
 * @returns {object|null}
 */
function readAdmin() {
  try {
    const raw = localStorage.getItem(ADMIN_KEY)
    return raw ? JSON.parse(raw) : null
  } catch {
    return null
  }
}

/**
 * 把 admin 资料写入缓存；传 null 表示删除。
 * @param {object|null} admin
 */
function persistAdmin(admin) {
  if (admin) {
    localStorage.setItem(ADMIN_KEY, JSON.stringify(admin))
  } else {
    localStorage.removeItem(ADMIN_KEY)
  }
}

export const useAuthStore = defineStore('auth', {
  state: () => ({
    // token 是“是否登录”的唯一判据，从缓存初始化，刷新后不必再问后端。
    token: localStorage.getItem(TOKEN_KEY) || '',
    admin: readAdmin(),
    // 只标记在本次页面生命周期里是否已用 /admin/me 校验过，不持久化。
    initialized: false
  }),
  getters: {
    // 后端可能只给用户名，展示名按 name → username → 固定文案依次兜底。
    displayName: (state) => state.admin?.name || state.admin?.username || '管理员'
  },
  actions: {
    /**
     * 登录并把会话写进内存与缓存。
     * @param {{ username: string, password: string }} payload
     * @returns {Promise<{ token: string, admin: object }>}
     * @throws 登录接口的错误原样抛出，由登录页决定是否额外提示
     */
    async login(payload) {
      const data = await loginApi(payload)
      this.token = data.token
      this.admin = data.admin
      this.initialized = true
      localStorage.setItem(TOKEN_KEY, data.token)
      persistAdmin(data.admin)
      return data
    },

    /**
     * 用 token 换取最新管理员资料；守卫在首次进入受保护页时调用。
     * 失败时由调用方清会话，本方法不吞异常。
     * @returns {Promise<object>}
     */
    async fetchMe() {
      const admin = await fetchMeApi()
      this.admin = admin
      persistAdmin(admin)
      this.initialized = true
      return admin
    },

    /**
     * 清空内存与缓存里的登录态，不发请求。
     * 401 回调与主动退出都走这里，保证两处清理范围一致。
     */
    clearAuth() {
      this.token = ''
      this.admin = null
      this.initialized = false
      localStorage.removeItem(TOKEN_KEY)
      localStorage.removeItem(ADMIN_KEY)
    },

    /**
     * 先通知后端记录退出（不会吊销 token），再清本地。
     * 网络失败不影响本地退出，否则断网时会卡在一个退不掉的登录态里。
     */
    async logout() {
      try {
        if (this.token) await logoutApi()
      } catch {
        // 网络失败也要结束本地会话
      } finally {
        this.clearAuth()
      }
    },

    /**
     * 改密成功后主动清会话：JWT 本身不会失效，但继续用旧凭据不利于确认改密结果。
     * @param {{ current_password: string, new_password: string }} payload
     */
    async changePassword(payload) {
      await changePasswordApi(payload)
      this.clearAuth()
    }
  }
})
