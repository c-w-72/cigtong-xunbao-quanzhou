/**
 * Axios 封装：管理端所有 HTTP 请求都从这里出去。
 *
 * 职责：拼 baseURL、自动带 token、识别后端统一响应体、把各种失败归一化成 Error，
 * 并在 401 时清本地会话后通知外部（main.js 里接到路由跳转）。
 * 依赖：axios、element-plus 的 ElMessage、后端约定 { code, message, data, errors }。
 * 被谁依赖：api/index.js；页面和 store 应只调 api 函数，不要绕开本文件直接用 axios。
 *
 * 扩展注意：
 * - 新增全局请求头或重试逻辑改这里，不要在每个 api 函数里各写一遍。
 * - 失败时抛出的是带 code / data / errors / status 的 Error，调用方可以按 code 分支处理。
 * - suppressError 只影响提示，不影响抛错；需要静默的请求在 config 里传它。
 */
import axios from 'axios'
import { ElMessage } from 'element-plus'

// 键名带项目前缀，避免和同域下其他练习工程共用 localStorage 时互相覆盖。
export const TOKEN_KEY = 'haisi_starter_admin_token'
export const ADMIN_KEY = 'haisi_starter_admin_profile'

let unauthorizedHandler = null

/**
 * 注册 401 之后的处理函数。
 * request.js 不认识路由，跳登录页的动作由 main.js 注入，避免工具层依赖视图层。
 * @param {() => void} handler 清完本地会话后调用
 */
export function setUnauthorizedHandler(handler) {
  unauthorizedHandler = handler
}

// 后端只给状态码、没给 message 时的兜底文案，集中一处便于统一口径。
const ERROR_MESSAGES = {
  400: '请求参数有误',
  401: '登录已失效，请重新登录',
  403: '没有权限执行该操作',
  404: '请求的资源不存在',
  409: '数据存在冲突',
  429: '操作过于频繁，请稍后重试',
  500: '服务器内部错误',
  503: '服务暂不可用，请稍后重试'
}

const request = axios.create({
  baseURL: import.meta.env.VITE_API_BASE || '/api',
  timeout: 30000
})

request.interceptors.request.use((config) => {
  // 每次请求现读 localStorage，而不是在模块里缓存一份：
  // 登录、退出、401 都由 store 与本文件写同一处，读同一处就不会出现两个状态。
  const token = localStorage.getItem(TOKEN_KEY)
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

/**
 * 把后端的 { code, message, data, errors } 或网络异常统一成一个 Error。
 * 这样页面只需要 catch 一次，用 error.code 区分业务分支，不用记住响应体长什么样。
 * @param {{ code?: number, message?: string, data?: any, errors?: any }} body
 * @returns {Error} 额外挂 code、data、errors；HTTP 失败时还有 status
 */
function buildError({ code, message, data, errors }) {
  const error = new Error(message || ERROR_MESSAGES[code] || '请求失败')
  error.code = code
  error.data = data ?? null
  error.errors = errors || null
  return error
}

function clearSession() {
  localStorage.removeItem(TOKEN_KEY)
  localStorage.removeItem(ADMIN_KEY)
}

/**
 * 401 的统一出口：先清本地会话，再提示并交给外部跳转。
 * 登录接口自己返回 401 表示密码错，不是会话失效，所以直接返回，交给页面提示。
 * @param {object} [config] 触发 401 的请求配置
 */
function handleUnauthorized(config) {
  clearSession()
  if (config?.url && String(config.url).includes('/admin/login')) return
  ElMessage.error('登录已失效，请重新登录')
  if (unauthorizedHandler) unauthorizedHandler()
}

// responseType=blob 时，后端 4xx/5xx 返回的 JSON 错误体也会被 axios 封装成 Blob，
// 必须先读成文本再按 JSON 解析，否则页面拿到的只是 [object Blob]。
async function readBlobPayload(data) {
  if (data instanceof Blob) {
    try {
      return JSON.parse(await data.text())
    } catch {
      return null
    }
  }
  return data
}

request.interceptors.response.use(
  async (response) => {
    // 下载类接口（如任务三导出 CSV）需要读响应头里的文件名，直接返回完整 response；
    // 若后端异常以 HTTP 200 返回 JSON 错误体，先按统一结构解包报错，避免把错误 JSON 当 CSV 下载。
    if (response.config.responseType === 'blob') {
      const contentType = (getHeader(response.headers, 'content-type') || response.data?.type || '').toLowerCase()
      if (contentType.includes('application/json')) {
        const body = await readBlobPayload(response.data)
        if (body && typeof body === 'object' && Object.prototype.hasOwnProperty.call(body, 'code') && body.code !== 0) {
          const error = buildError(body)
          if (body.code === 401) {
            handleUnauthorized(response.config)
          } else if (!response.config.suppressError) {
            ElMessage.error(error.message)
          }
          return Promise.reject(error)
        }
      }
      return response
    }
    const body = response.data
    // 后端约定所有接口都回统一结构，code === 0 才算成功，
    // 页面拿到的直接是 data，不必每处都写 response.data.data。
    if (body && typeof body === 'object' && Object.prototype.hasOwnProperty.call(body, 'code')) {
      if (body.code === 0) return body.data
      const error = buildError(body)
      if (body.code === 401) {
        handleUnauthorized(response.config)
      } else if (!response.config.suppressError) {
        ElMessage.error(error.message)
      }
      return Promise.reject(error)
    }
    // 非统一结构的响应（例如后端直接返回文件或纯文本）原样交给调用方。
    return body
  },
  async (error) => {
    // 走到这里说明 HTTP 状态非 2xx 或根本没连上：状态码、后端 message 都可能缺失，
    // 所以按“响应体 code → HTTP status → -1”依次兜底，保证 error.code 始终可判断。
    const status = error.response?.status
    const body = await readBlobPayload(error.response?.data)
    const code = body?.code ?? status ?? -1
    const message = body?.message || ERROR_MESSAGES[code] || error.message || '网络请求失败'

    if (status === 401 || code === 401) {
      handleUnauthorized(error.config)
    } else if (!error.config?.suppressError) {
      ElMessage.error(message)
    }

    const apiError = buildError({ code, message, data: body?.data, errors: body?.errors })
    apiError.status = status
    return Promise.reject(apiError)
  }
)

function getHeader(headers, name) {
  if (!headers) return ''
  if (typeof headers.get === 'function') {
    const value = headers.get(name)
    if (value != null) return String(value)
  }
  const target = name.toLowerCase()
  for (const [key, value] of Object.entries(headers)) {
    if (key.toLowerCase() === target && value != null) return String(value)
  }
  return ''
}

/**
 * 触发浏览器下载 blob 响应，并按 Content-Disposition 还原文件名。
 * @param {import('axios').AxiosResponse} response responseType='blob' 的完整响应
 * @param {string} [fallbackName='download.csv'] 响应头未提供文件名时的默认名
 * @returns {string} 实际使用的文件名
 */
export function downloadResponse(response, fallbackName = 'download.csv') {
  const disposition = getHeader(response.headers, 'content-disposition')
  let filename = fallbackName

  // 优先解析 RFC 5987 的 filename*=UTF-8'lang'，兼容中文文件名；非法或缺失时退回 ASCII filename。
  const utf8Match = /filename\*=UTF-8'[^']*'([^;]+)/i.exec(disposition)
  const asciiMatch = /filename="?([^";]+)"?/i.exec(disposition)
  const asciiName = asciiMatch ? asciiMatch[1].trim() : ''
  if (utf8Match) {
    try {
      const cleaned = utf8Match[1].trim().replace(/^"|"$/g, '')
      filename = decodeURIComponent(cleaned) || asciiName || fallbackName
    } catch {
      filename = asciiName || fallbackName
    }
  } else if (asciiName) {
    filename = asciiName
  }

  const blob = response.data instanceof Blob ? response.data : new Blob([response.data])
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  // 延迟释放对象 URL，避免部分浏览器在触发下载读取前过早失效。
  setTimeout(() => URL.revokeObjectURL(url), 1000)
  return filename
}

export default request
