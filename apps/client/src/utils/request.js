/**
 * 用户端请求封装。
 *
 * 职责：拼接接口前缀、自动带设备 ID、解析后端统一的 { code, message, data } 结构，
 * 失败时抛 RequestError 并默认弹一次 toast。
 * 依赖：utils/device.js 的 getDeviceId；uni.request；构建变量 VITE_API_BASE。
 * 被谁依赖：起点页 pages/index/index.vue 与你在 src/api/ 下写的请求模块都从这里导入 get / post / put / del，页面不要直接调 uni.request。
 * 扩展与跨端：uni.request 本身兼容 H5 与小程序；登录态、重试等通用逻辑加在本文件，
 * 保持错误结构一致，页面只处理成功数据和一条可读的错误文案。
 */

import { getDeviceId } from './device.js'

// 开发与构建时都读 VITE_API_BASE。开发时默认的 /api 由 vite.config.js 的代理转发到后端；
// 去掉末尾斜杠，避免和下面拼接 url 时出现 /api//xxx。
const RAW_BASE = import.meta.env.VITE_API_BASE || '/api'
export const BASE_URL = RAW_BASE.replace(/\/+$/, '')

/**
 * 请求失败时抛出的统一错误类型。页面可以按 statusCode / code 区分处理，
 * 也可以直接把 message 显示给用户。
 */
export class RequestError extends Error {
  /**
   * @param {string} message 可直接展示的错误文案
   * @param {{ code?: number|string, data?: any, errors?: any, statusCode?: number }} [options]
   */
  constructor(message, options = {}) {
    super(message)
    this.name = 'RequestError'
    this.code = options.code
    this.data = options.data
    this.errors = options.errors
    this.statusCode = options.statusCode
  }
}

/**
 * 统一错误提示。截断到 40 个字符，因为部分端的 toast 对超长文案展示不全。
 * @param {string} title 错误文案
 */
function toast(title) {
  if (!title) return
  uni.showToast({
    title: String(title).slice(0, 40),
    icon: 'none',
    duration: 2400
  })
}

/**
 * GET 请求前清掉空参数，避免把 undefined / null / 空串拼进查询串。
 * @param {object} params 原始查询参数
 * @returns {any} 只保留有值参数的副本；非对象原样返回
 */
function cleanParams(params) {
  if (!params || typeof params !== 'object') return params
  const next = {}
  Object.keys(params).forEach((key) => {
    const value = params[key]
    if (value === undefined || value === null || value === '') return
    next[key] = value
  })
  return next
}

/**
 * 从响应体或 HTTP 状态码推导一句用户能看懂的错误文案。
 * @param {any} body 响应体
 * @param {number} statusCode HTTP 状态码
 * @returns {string} 优先用后端 message，没有时按状态码给兜底文案
 */
function resolveMessage(body, statusCode) {
  if (body && typeof body.message === 'string' && body.message.trim()) {
    return body.message
  }
  if (statusCode === 404) return '内容不存在或已下架'
  if (statusCode === 429) return '请求过于频繁，请稍后再试'
  if (statusCode === 503) return '服务暂不可用，请稍后重试'
  if (statusCode >= 500) return '服务器开小差了，请稍后重试'
  return '请求失败，请稍后重试'
}

/**
 * 发起一次请求。成功时只 resolve 后端 data，失败时 reject 一个 RequestError。
 * @param {object} [options] 请求选项
 * @param {string} options.url 以 / 开头的接口路径，不含 BASE_URL
 * @param {string} [options.method='GET'] 请求方法
 * @param {object} [options.data] GET 时是查询参数，其他方法时是请求体
 * @param {object} [options.header] 额外请求头，同名时覆盖默认头
 * @param {number} [options.timeout=15000] 超时时间，单位毫秒
 * @param {boolean} [options.showError=true] 失败时是否自动 toast；要自定义提示时传 false
 * @returns {Promise<any>} 后端统一结构里的 data 字段
 * @throws {RequestError} HTTP 非 2xx、业务 code 非 0、超时或网络失败
 */
export function request(options = {}) {
  const {
    url,
    method = 'GET',
    data,
    header = {},
    timeout = 15000,
    showError = true
  } = options

  return new Promise((resolve, reject) => {
    uni.request({
      url: `${BASE_URL}${url}`,
      method,
      // GET 的参数走查询串，先清掉空值；其他方法的请求体保持原样，避免误删有意义的空字段。
      data: method === 'GET' ? cleanParams(data) : data,
      timeout,
      header: {
        'Content-Type': 'application/json',
        Accept: 'application/json',
        // 用户端没有账号密码，后端靠这个头识别设备；每次请求都取一次，确保首次启动也有值。
        'X-Device-Id': getDeviceId(),
        ...header
      },
      success(response) {
        const body = response.data
        const statusCode = response.statusCode
        // 只有 HTTP 2xx 且业务 code 为 0 才算成功，防止把错误响应当成数据继续渲染。
        if (statusCode >= 200 && statusCode < 300 && body && body.code === 0) {
          resolve(body.data)
          return
        }

        const code = body && typeof body.code === 'number' ? body.code : statusCode
        const error = new RequestError(resolveMessage(body, statusCode), {
          code,
          data: body ? body.data : null,
          errors: body ? body.errors : null,
          statusCode
        })
        if (showError) toast(error.message)
        reject(error)
      },
      fail(result) {
        // uni.request 的 fail 不分网络断开和超时，只能从 errMsg 里判断。
        const isTimeout = String(result && result.errMsg).includes('timeout')
        const error = new RequestError(
          isTimeout
            ? '请求超时，请检查网络后重试；已下载的离线研学包可在首页/详情阅读'
            : '网络不可用。请检查网络，或到「我的研学 → 离线研学包」确认已下载离线内容',
          { code: 0, statusCode: 0 }
        )
        if (showError) toast(error.message)
        reject(error)
      }
    })
  })
}

/**
 * GET 快捷方法。
 * @param {string} url 接口路径
 * @param {object} [params] 查询参数，空值会在发送前被清掉
 * @param {object} [options] 透传给 request 的其他选项
 * @returns {Promise<any>} 后端 data
 */
export function get(url, params, options = {}) {
  return request({ url, method: 'GET', data: params, ...options })
}

/**
 * POST 快捷方法。
 * @param {string} url 接口路径
 * @param {object} [data] 请求体
 * @param {object} [options] 透传给 request 的其他选项
 * @returns {Promise<any>} 后端 data
 */
export function post(url, data, options = {}) {
  return request({ url, method: 'POST', data, ...options })
}

/**
 * PUT 快捷方法（如修改个人资料 PUT /api/me）。
 * @param {string} url 接口路径
 * @param {object} [data] 请求体
 * @param {object} [options] 透传给 request 的其他选项
 * @returns {Promise<any>} 后端 data
 */
export function put(url, data, options = {}) {
  return request({ url, method: 'PUT', data, ...options })
}

/**
 * DELETE 快捷方法（如取消收藏 DELETE /api/favorites/{spot_id}）。
 * 命名为 del 避免与 JavaScript 保留字 delete 冲突。
 * @param {string} url 接口路径
 * @param {object} [data] 可选请求体或参数
 * @param {object} [options] 透传给 request 的其他选项
 * @returns {Promise<any>} 后端 data
 */
export function del(url, data, options = {}) {
  return request({ url, method: 'DELETE', data, ...options })
}
