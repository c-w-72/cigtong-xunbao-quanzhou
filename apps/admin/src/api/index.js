/**
 * 管理端请求函数集合。
 *
 * 职责：把后端接口包装成页面可直接 await 的函数，路径统一取自 @haisi/starter-contracts。
 * 依赖：../utils/request（Axios 实例，负责 token、统一响应与错误提示）、packages/contracts 的 API 常量。
 * 被谁依赖：stores/auth.js 与后续新增的页面。
 *
 * 扩展注意：新接口先确认后端路由，再把路径加进 packages/contracts 的 API，
 * 然后在这里补一个函数；返回值已经是后端 data 字段，页面不用再解一层。
 */
import { API } from '@haisi/starter-contracts'
import request from '../utils/request'

/**
 * 探测后端与数据库连通状态，用于起点页自检。
 * suppressError: 起点页自己渲染连接状态，不额外弹全局错误提示。
 * @returns {Promise<{ status: string, db: string, version: string }>}
 */
export function fetchHealth() {
  return request.get(API.health, { suppressError: true })
}

/**
 * 管理员登录。
 * @param {{ username: string, password: string }} data 登录表单
 * @returns {Promise<{ token: string, admin: object }>} 由 auth store 负责落地保存
 * @throws 凭证错误时 code 为 401；其余失败由 request 统一提示
 */
export function login(data) {
  return request.post(API.adminLogin, data)
}

/**
 * 拉取当前登录管理员资料，用于刷新页面后确认 token 仍然有效。
 * @returns {Promise<object>} 管理员信息
 */
export function fetchMe() {
  return request.get(API.adminMe)
}

/**
 * 通知后端结束会话。
 * suppressError: 退出时后端失败不该再弹一条错误，本地登录态仍会被清掉。
 * @returns {Promise<void>}
 */
export function logout() {
  return request.post(API.adminLogout, null, { suppressError: true })
}

/**
 * 修改当前管理员密码。
 * @param {{ current_password: string, new_password: string }} data 新旧密码
 * @returns {Promise<void>} 后端不会主动作废旧 token；前端清会话后重新登录
 */
export function changePassword(data) {
  return request.put(API.adminPassword, data)
}
