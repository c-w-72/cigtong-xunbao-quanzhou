/**
 * 语音工具：TTS 朗读 + H5 录音转 PCM16k（供 ASR 上传）。
 *
 * 设计：
 * - TTS 优先请求后端 /api/tts（讯飞合成，mp3）；接口不可用时退回浏览器 speechSynthesis；
 * - 同一时间只允许一段朗读，再次朗读/离开页面会自动停掉上一段；
 * - 录音用 getUserMedia + Web Audio 采集 16k/16bit/单声道 PCM（讯飞听写要求的格式），
 *   必须运行在 HTTPS 或 localhost 下（浏览器安全限制），不支持时抛出可展示的错误文案。
 */
import { BASE_URL } from './request.js'
import { getDeviceId } from './device.js'

let session = 0
let audio = null
let audioUrl = ''
let activeEnd = null

function clearMedia() {
  if (audio) {
    try {
      audio.pause()
    } catch (error) {
      // 忽略暂停失败
    }
    audio = null
  }
  if (audioUrl) {
    try {
      URL.revokeObjectURL(audioUrl)
    } catch (error) {
      // 忽略释放失败
    }
    audioUrl = ''
  }
  if (typeof window !== 'undefined' && window.speechSynthesis) {
    try {
      window.speechSynthesis.cancel()
    } catch (error) {
      // 忽略取消失败
    }
  }
}

/** 停止当前朗读（会回调上一次 speakText 的 onEnd）。 */
export function stopSpeaking() {
  session += 1
  const end = activeEnd
  activeEnd = null
  clearMedia()
  if (end) end()
}

/**
 * 朗读一段文本：先走服务端讯飞 TTS，失败退回浏览器语音。
 * @param {string} text 要朗读的文本
 * @param {{ onEnd?: () => void, onError?: (message: string) => void, rate?: number }} [handlers]
 */
export function speakText(text, handlers = {}) {
  const content = String(text || '').trim()
  const rate = Math.min(2, Math.max(0.5, Number(handlers.rate) || 1))
  const lang = String(handlers.lang || 'zh-CN')
  if (!content) {
    if (handlers.onError) handlers.onError('没有可朗读的内容')
    return
  }
  session += 1
  const mySession = session
  const prevEnd = activeEnd
  activeEnd = handlers.onEnd || null
  clearMedia()
  if (prevEnd) prevEnd()

  const finish = () => {
    if (mySession !== session) return
    activeEnd = null
    clearMedia()
    if (handlers.onEnd) handlers.onEnd()
  }
  let fallbackStarted = false
  const failAll = (message) => {
    if (mySession !== session) return
    activeEnd = null
    clearMedia()
    // 失败只通知 onError（由调用方复位 loading/朗读 UI），不能再触发 onEnd，
    // 否则连续播放会把失败当正常结束而继续请求下一段。
    if (handlers.onError) handlers.onError(message)
  }
  const fallback = (message) => {
    if (mySession !== session || fallbackStarted) return
    fallbackStarted = true
    clearMedia()
    if (
      typeof window === 'undefined' ||
      !window.speechSynthesis ||
      typeof SpeechSynthesisUtterance === 'undefined'
    ) {
      failAll(message || '当前浏览器不支持朗读')
      return
    }
    try {
      const utterance = new SpeechSynthesisUtterance(content)
      utterance.lang = lang
      utterance.rate = Math.min(2, 0.95 * rate)
      utterance.onend = finish
      utterance.onerror = () => failAll('浏览器朗读失败')
      window.speechSynthesis.speak(utterance)
    } catch (error) {
      failAll('浏览器朗读不可用')
    }
  }

  // 非中文导览（English / 闽南语试读）直接使用浏览器语音；后端讯飞 TTS 固定中文发音人
  if (lang !== 'zh-CN') {
    fallback('')
    return
  }

  if (typeof fetch !== 'function' || typeof Audio === 'undefined' || typeof URL === 'undefined') {
    fallback('当前环境不支持语音合成')
    return
  }

  fetch(`${BASE_URL}/tts`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'X-Device-Id': getDeviceId()
    },
    body: JSON.stringify({ text: content.slice(0, 2000) })
  })
    .then(async (response) => {
      if (!response.ok) {
        let message = '语音合成暂时不可用'
        try {
          const body = await response.json()
          if (body && body.message) message = body.message
        } catch (error) {
          // 非 JSON 错误体就用默认文案
        }
        throw new Error(message)
      }
      return response.blob()
    })
    .then((blob) => {
      if (mySession !== session) return null
      audioUrl = URL.createObjectURL(blob)
      audio = new Audio(audioUrl)
      audio.playbackRate = rate
      audio.onended = finish
      audio.onerror = () => fallback('音频播放失败')
      return audio.play()
    })
    .catch((error) => {
      if (mySession !== session) return
      fallback(error && error.message ? error.message : '朗读失败')
    })
}

/** 合并 Float32 分块。 */
function mergeFloatChunks(chunks) {
  let total = 0
  chunks.forEach((chunk) => {
    total += chunk.length
  })
  const merged = new Float32Array(total)
  let offset = 0
  chunks.forEach((chunk) => {
    merged.set(chunk, offset)
    offset += chunk.length
  })
  return merged
}

/** 重采样到 16k 并转成 16bit 小端 PCM。 */
function encodePcm16k(chunks, sampleRate) {
  const merged = mergeFloatChunks(chunks)
  if (!merged.length) return new Uint8Array(0)
  const ratio = sampleRate / 16000
  const outLength = Math.max(1, Math.floor(merged.length / ratio))
  const pcm = new Int16Array(outLength)
  for (let index = 0; index < outLength; index += 1) {
    const pos = index * ratio
    const left = Math.floor(pos)
    const frac = pos - left
    const a = merged[left] || 0
    const b = left + 1 < merged.length ? merged[left + 1] : a
    const sample = Math.max(-1, Math.min(1, a + (b - a) * frac))
    pcm[index] = sample < 0 ? sample * 0x8000 : sample * 0x7fff
  }
  return new Uint8Array(pcm.buffer)
}

/**
 * 开始录音，返回 { stop(), cancel() }；stop() 返回 16k/16bit/单声道 PCM 字节。
 * 需要 HTTPS / localhost 与用户手势触发（按钮点击）。
 */
export async function createPcmRecorder() {
  if (typeof navigator === 'undefined' || !navigator.mediaDevices?.getUserMedia) {
    throw new Error('当前环境不支持录音，请用手机浏览器并通过 HTTPS 打开')
  }
  if (typeof window === 'undefined' || (!window.AudioContext && !window.webkitAudioContext)) {
    throw new Error('当前浏览器不支持录音')
  }
  let stream = null
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true })
  } catch (error) {
    throw new Error('无法使用麦克风，请允许权限并用 HTTPS 打开页面')
  }
  const AudioCtx = window.AudioContext || window.webkitAudioContext
  const ctx = new AudioCtx()
  if (ctx.state === 'suspended') {
    try {
      await ctx.resume()
    } catch (error) {
      // 部分浏览器需要用户手势后自动 resume；失败时继续，停止时用空音频兜底
    }
  }
  const source = ctx.createMediaStreamSource(stream)
  const processor = ctx.createScriptProcessor(4096, 1, 1)
  const chunks = []
  let recording = true
  processor.onaudioprocess = (event) => {
    if (!recording) return
    chunks.push(new Float32Array(event.inputBuffer.getChannelData(0)))
  }
  source.connect(processor)
  processor.connect(ctx.destination)

  const cleanup = () => {
    try {
      processor.disconnect()
    } catch (error) {
      // 忽略断开失败
    }
    try {
      source.disconnect()
    } catch (error) {
      // 忽略断开失败
    }
    stream.getTracks().forEach((track) => {
      try {
        track.stop()
      } catch (error) {
        // 忽略停止失败
      }
    })
    try {
      ctx.close()
    } catch (error) {
      // 忽略关闭失败
    }
  }

  const stop = async () => {
    if (!recording) return new Uint8Array(0)
    recording = false
    const sampleRate = ctx.sampleRate
    cleanup()
    return encodePcm16k(chunks, sampleRate)
  }

  const cancel = () => {
    if (!recording) return
    recording = false
    cleanup()
  }

  return { stop, cancel }
}

/** 上传 PCM 给后端 ASR，返回识别文本。 */
export async function transcribePcm(pcm) {
  if (typeof fetch !== 'function') {
    throw new Error('当前端不支持语音识别，请用键盘输入')
  }
  const response = await fetch(`${BASE_URL}/asr`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/octet-stream',
      'X-Device-Id': getDeviceId()
    },
    body: pcm
  })
  let body = null
  try {
    body = await response.json()
  } catch (error) {
    // 错误体不是 JSON 时用默认文案
  }
  if (!response.ok || !body || body.code !== 0) {
    throw new Error((body && body.message) || '语音识别失败，请改用键盘输入')
  }
  return (body.data && body.data.text) || ''
}
