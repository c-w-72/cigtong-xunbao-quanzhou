/**
 * 设备标识工具。
 *
 * 职责：生成并持久化一个 UUID v4，作为当前浏览器 / 小程序的设备身份。
 * 依赖：H5 的 localStorage、crypto，以及 uni-app 的 uni.getStorageSync / uni.setStorageSync。
 * 被谁依赖：App.vue 启动时调用 ensureDeviceId；utils/request.js 每次发请求前调用 getDeviceId。
 * 扩展与跨端：H5 先用 localStorage，小程序没有时回落到 uni 存储。DEVICE_KEY 决定老设备能否
 * 继续用原来的 ID，改键名前先确认是否需要兼容已生成的数据。
 */

const DEVICE_KEY = 'haisi_device_id'
const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i

function randomBytes(length) {
  const bytes = new Uint8Array(length)
  if (typeof crypto !== 'undefined' && typeof crypto.getRandomValues === 'function') {
    crypto.getRandomValues(bytes)
    return bytes
  }
  for (let index = 0; index < length; index += 1) {
    bytes[index] = Math.floor(Math.random() * 256)
  }
  return bytes
}

function toHex(byte) {
  return byte.toString(16).padStart(2, '0')
}

/**
 * 生成 UUID v4。优先用 crypto.randomUUID；它只在安全上下文（HTTPS / localhost）可用，
 * 不满足时退回随机字节手工拼装。
 * @returns {string} 形如 xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx 的小写十六进制字符串
 */
export function createUuidV4() {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    try {
      return crypto.randomUUID()
    } catch (error) {
      // 非安全上下文下 randomUUID 可能不可用，继续走字节拼接。
    }
  }

  const bytes = randomBytes(16)
  // 按 UUID v4 规范写入版本位与变体位，保证生成结果能通过上面的 UUID_RE 校验。
  bytes[6] = (bytes[6] & 0x0f) | 0x40
  bytes[8] = (bytes[8] & 0x3f) | 0x80
  const hex = Array.from(bytes, toHex)
  return [
    hex.slice(0, 4).join(''),
    hex.slice(4, 6).join(''),
    hex.slice(6, 8).join(''),
    hex.slice(8, 10).join(''),
    hex.slice(10, 16).join('')
  ].join('-')
}

function readDeviceId() {
  // 先读 localStorage：H5 同步可用且不依赖 uni 运行时；小程序没有它时再回落 uni 存储。
  try {
    const value = localStorage.getItem(DEVICE_KEY)
    if (value) return value
  } catch (error) {
    // 本地存储不可用时尝试 uni 存储。
  }

  try {
    return uni.getStorageSync(DEVICE_KEY) || ''
  } catch (error) {
    return ''
  }
}

function writeDeviceId(value) {
  // 优先写 localStorage；隐私模式或配额不足时写入会抛错，再改用 uni 存储。
  let saved = false
  try {
    localStorage.setItem(DEVICE_KEY, value)
    saved = true
  } catch (error) {
    saved = false
  }

  if (!saved) {
    try {
      uni.setStorageSync(DEVICE_KEY, value)
    } catch (error) {
      // 存储完全不可用时仍返回本次生成的 ID，保证当前会话可请求。
    }
  }
  return value
}

/**
 * 读取本机设备 ID；没有或格式不合法时生成一个并保存。
 * @param {boolean} [force=false] 为 true 时忽略已有值，强制重新生成
 * @returns {string} 可放进 X-Device-Id 请求头的设备 ID
 */
export function ensureDeviceId(force = false) {
  const current = readDeviceId()
  if (!force && current && UUID_RE.test(current)) {
    return current
  }
  return writeDeviceId(createUuidV4())
}

/**
 * 取当前设备 ID，没有就现场生成。请求层每次发送前都会经过这里。
 * @returns {string} 设备 ID
 */
export function getDeviceId() {
  return ensureDeviceId(false)
}

/**
 * 把设备 ID 处理成可展示的脱敏串，避免把完整 ID 贴到页面上。
 * @param {string} deviceId 原始设备 ID
 * @returns {string} 前 4 位 + **** + 后 4 位；8 位及以下只留首位，空值返回“未生成”
 */
export function maskDeviceId(deviceId) {
  const value = String(deviceId || '').trim()
  if (!value) return '未生成'
  if (value.length <= 8) return `${value.slice(0, 1)}****`
  return `${value.slice(0, 4)}****${value.slice(-4)}`
}

// 导出键名，调试或清理本机存储时可以直接复用同一个字符串。
export { DEVICE_KEY }
