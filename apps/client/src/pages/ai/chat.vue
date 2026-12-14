<!--
  pages/ai/chat.vue：AI 小导游对话页（SSE 流式）。

  职责：展示欢迎语与建议问题；发送问题时逐帧渲染 meta / delta / done / error；
  提供「停止」按钮（abort），已生成文本保留。
  依赖：api/index.js 的 fetchAiWelcome；utils/request.js 的 BASE_URL 与 utils/device.js；
  后端 POST /api/ai/chat（SSE）。
  路由参数：spot_id（可选，带了就让小导游围绕该点位答）。

  跨端说明：H5 用 fetch + ReadableStream 真流式；不支持流的小程序端退回 uni.request，
  在 success 里整包解析同一套 SSE 文本，页面逻辑不变。
-->
<template>
  <view class="page">
    <view class="intro">
      <text class="intro__title">{{ welcome.site_name || '刺桐寻宝 AI 小导游' }}</text>
      <text class="intro__text">{{ welcome.welcome_text }}</text>
      <view class="chips">
        <text
          v-for="(q, index) in welcome.suggested_questions || []"
          :key="index"
          class="chip"
          @click="useSuggestion(q)"
        >{{ q }}</text>
      </view>
    </view>

    <view class="messages">
      <view v-for="(msg, index) in messages" :key="index" class="msg" :class="`msg--${msg.role}`">
        <text class="msg__role">{{ msg.role === 'user' ? '我' : '小导游' }}</text>
        <text class="msg__text">{{ msg.content || (msg.pending ? '正在思考…' : '') }}</text>
        <text v-if="msg.error" class="msg__error">{{ msg.error }}</text>
      </view>
    </view>

    <view class="composer">
      <input
        v-model="question"
        class="composer__input"
        placeholder="问问这个点位的来历、看点或小任务"
        confirm-type="send"
        :disabled="streaming"
        @confirm="send"
      />
      <button v-if="!streaming" class="composer__btn" @click="send">发送</button>
      <button v-else class="composer__btn composer__btn--stop" @click="stop">停止</button>
    </view>
  </view>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { onLoad, onUnload } from '@dcloudio/uni-app'
import { fetchAiWelcome } from '../../api/index.js'
import { BASE_URL } from '../../utils/request.js'
import { getDeviceId } from '../../utils/device.js'

const spotId = ref(0)
const welcome = reactive({ site_name: '', welcome_text: '正在准备…', suggested_questions: [] })
const messages = ref([])
const question = ref('')
const streaming = ref(false)

let controller = null
let requestTask = null

async function loadWelcome() {
  try {
    const data = await fetchAiWelcome(spotId.value || undefined)
    Object.assign(welcome, data)
    uni.setNavigationBarTitle({ title: data.spot_name ? `AI · ${data.spot_name}` : 'AI 小导游' })
  } catch (error) {
    welcome.welcome_text = error?.message || '欢迎语加载失败，仍然可以直接提问'
  }
}

function useSuggestion(text) {
  question.value = text
  send()
}

/** 把 SSE 文本块解析成 { event, data } 列表；不完整的尾块留在 buffer 里。 */
function takeFrames(buffer) {
  const frames = []
  let rest = buffer
  let index = rest.indexOf('\n\n')
  while (index !== -1) {
    const block = rest.slice(0, index).trim()
    rest = rest.slice(index + 2)
    if (block) {
      let event = 'message'
      let data = ''
      block.split('\n').forEach((line) => {
        if (line.startsWith('event:')) event = line.slice(6).trim()
        else if (line.startsWith('data:')) data += line.slice(5).trim()
      })
      if (data) frames.push({ event, data })
    }
    index = rest.indexOf('\n\n')
  }
  return { frames, rest }
}

/** 处理一帧：delta 追加文本，done 收尾，error 标红。 */
function handleFrame(frame, assistant) {
  let payload = {}
  try {
    payload = JSON.parse(frame.data)
  } catch {
    return
  }
  if (frame.event === 'delta') {
    assistant.content += payload.content || ''
  } else if (frame.event === 'done') {
    assistant.pending = false
    assistant.logId = payload.log_id
  } else if (frame.event === 'error') {
    assistant.pending = false
    assistant.error = payload.message || '大模型暂时不可用'
  }
}

/** H5：fetch + ReadableStream 真流式。 */
async function sendByFetch(assistant, payload) {
  controller = new AbortController()
  const response = await fetch(`${BASE_URL}/ai/chat`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'text/event-stream',
      'X-Device-Id': getDeviceId()
    },
    body: JSON.stringify(payload),
    signal: controller.signal
  })
  if (!response.ok || !response.body) {
    const text = await response.text()
    let message = '提问失败'
    try {
      message = JSON.parse(text).message || message
    } catch {
      // 非 JSON 就用默认文案
    }
    throw new Error(message)
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const parsed = takeFrames(buffer)
    buffer = parsed.rest
    parsed.frames.forEach((frame) => handleFrame(frame, assistant))
  }
}

/** 兜底：uni.request 整包返回后统一解析。 */
function sendByUniRequest(assistant, payload) {
  return new Promise((resolve, reject) => {
    requestTask = uni.request({
      url: `${BASE_URL}/ai/chat`,
      method: 'POST',
      header: {
        'Content-Type': 'application/json',
        Accept: 'text/event-stream',
        'X-Device-Id': getDeviceId()
      },
      data: payload,
      timeout: 60000,
      success(res) {
        const text = typeof res.data === 'string' ? res.data : JSON.stringify(res.data)
        const parsed = takeFrames(`${text}\n\n`)
        parsed.frames.forEach((frame) => handleFrame(frame, assistant))
        resolve()
      },
      fail(err) {
        reject(new Error(String(err?.errMsg || '网络异常')))
      }
    })
  })
}

async function send() {
  const text = question.value.trim()
  if (!text || streaming.value) return

  messages.value.push({ role: 'user', content: text })
  const assistant = reactive({ role: 'assistant', content: '', pending: true, error: '' })
  messages.value.push(assistant)
  question.value = ''
  streaming.value = true

  const payload = { question: text, stream: true }
  if (spotId.value) payload.spot_id = spotId.value

  try {
    if (typeof fetch === 'function') {
      await sendByFetch(assistant, payload)
    } else {
      await sendByUniRequest(assistant, payload)
    }
    assistant.pending = false
  } catch (error) {
    assistant.pending = false
    // 主动停止会把 AbortError 抛出来，这种情况保留已生成内容、不标红
    if (error?.name !== 'AbortError') {
      assistant.error = error?.message || '提问失败，请稍后重试'
    }
  } finally {
    streaming.value = false
    controller = null
    requestTask = null
  }
}

function stop() {
  if (controller) controller.abort()
  if (requestTask) requestTask.abort()
  streaming.value = false
  const last = messages.value[messages.value.length - 1]
  if (last && last.role === 'assistant') last.pending = false
  uni.showToast({ title: '已停止，保留已生成内容', icon: 'none' })
}

onLoad((query) => {
  spotId.value = Number(query?.spot_id || 0)
  loadWelcome()
})

onUnload(() => {
  if (controller) controller.abort()
  if (requestTask) requestTask.abort()
})
</script>

<style scoped>
.page {
  min-height: 100vh;
  padding: 20px 18px 120px;
  box-sizing: border-box;
  background: #f7f3ea;
}

.intro {
  background: #fff;
  border-radius: 16px;
  padding: 16px;
}

.intro__title {
  display: block;
  color: #0b3c5d;
  font-size: 18px;
  font-weight: 700;
}

.intro__text {
  display: block;
  margin-top: 8px;
  color: #4b5563;
  font-size: 14px;
  line-height: 1.8;
}

.chips {
  margin-top: 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.chip {
  padding: 10px 12px;
  background: #f7f3ea;
  border-radius: 10px;
  color: #0b3c5d;
  font-size: 13px;
  line-height: 1.6;
}

.messages {
  margin-top: 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.msg {
  max-width: 92%;
  padding: 12px 14px;
  border-radius: 14px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.msg--user {
  align-self: flex-end;
  background: #0b3c5d;
}

.msg--assistant {
  align-self: flex-start;
  background: #fff;
  border: 1px solid #ece6da;
}

.msg__role {
  font-size: 11px;
  color: #9ca3af;
}

.msg--user .msg__role {
  color: #9fc3d6;
}

.msg__text {
  font-size: 14px;
  line-height: 1.8;
  color: #374151;
  white-space: pre-wrap;
}

.msg--user .msg__text {
  color: #f7f3ea;
}

.msg__error {
  color: #c0392b;
  font-size: 12px;
}

.composer {
  position: fixed;
  left: 12px;
  right: 12px;
  bottom: 12px;
  display: flex;
  gap: 10px;
  padding: 8px;
  background: #fff;
  border-radius: 14px;
  box-shadow: 0 8px 24px rgba(11, 60, 93, 0.12);
}

.composer__input {
  flex: 1;
  height: 44px;
  padding: 0 12px;
  background: #f7f3ea;
  border-radius: 10px;
  font-size: 14px;
}

.composer__btn {
  margin: 0;
  padding: 0 18px;
  height: 44px;
  line-height: 44px;
  border-radius: 10px;
  background: #0b3c5d;
  color: #f7f3ea;
  font-size: 14px;
  font-weight: 700;
  border: none;
}

.composer__btn--stop {
  background: #e76f51;
}
</style>
