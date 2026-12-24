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
      <view class="session-bar">
        <text class="session-bar__state">{{ conversationId ? `多轮对话中 · 已进行 ${turnCount} 轮，可继续追问` : '新会话 · 可连续追问，上下文自动带入' }}</text>
        <view class="session-bar__actions">
          <text class="session-bar__btn" @click="newConversation">＋ 新会话</text>
          <text class="session-bar__btn" @click="openHistory">🕘 历史会话</text>
        </view>
      </view>
      <view class="guide-bar" :class="{ 'guide-bar--on': voiceGuide }">
        <view class="guide-bar__body">
          <text class="guide-bar__title">🎙 AI 语音导游模式</text>
          <text class="guide-bar__sub">{{ voiceGuide ? '已开启：点「说话」录音 → 识别后自动发送 → 回答完成自动朗读；再点右侧按钮退出' : '开启后免打字：语音识别完自动发送，AI 回答完成自动朗读，适合边走边问' }}</text>
        </view>
        <view class="guide-bar__btn" @click="toggleVoiceGuide">{{ voiceGuide ? '已开启' : '开启' }}</view>
      </view>
    </view>

    <view class="messages">
      <view v-for="(msg, index) in messages" :key="index" class="msg" :class="`msg--${msg.role}`">
        <text class="msg__role">{{ msg.role === 'user' ? '我' : '小导游' }}</text>
        <text class="msg__text">{{ msg.content || (msg.pending ? '正在思考…' : '') }}</text>
        <text v-if="msg.error" class="msg__error">{{ msg.error }}</text>
        <view v-if="msg.role === 'assistant' && msg.content && !msg.pending" class="msg__tools">
          <text class="msg__read" @click="readMessage(msg, index)">
            {{ speakingKey === `msg-${index}` ? '停止朗读' : '🔊 朗读' }}
          </text>
        </view>
        <text
          v-if="msg.role === 'assistant' && !msg.pending && msg.citations && msg.citations.length"
          class="msg__source"
        >📎 依据讲解词：{{ msg.citations.join('、') }}</text>
        <text
          v-if="msg.role === 'assistant' && !msg.pending && msg.boundary && msg.boundary.length"
          class="msg__guard"
        >🛡 已守边界：{{ msg.boundary.join('、') }}</text>
      </view>
    </view>

    <view v-if="voiceHint" class="voice-tip">{{ voiceHint }}</view>
    <view class="composer">
      <input
        v-model="question"
        class="composer__input"
        placeholder="问问这个点位的来历、看点或小任务"
        confirm-type="send"
        :disabled="streaming || recording || transcribing"
        @confirm="send"
      />
      <button
        class="composer__mic"
        :class="{ 'is-recording': recording }"
        :disabled="streaming || transcribing"
        @click="toggleMic"
      >{{ transcribing ? '识别中' : recording ? '结束' : (voiceGuide ? '说话' : '语音') }}</button>
      <button v-if="!streaming" class="composer__btn" :disabled="recording || transcribing" @click="send">发送</button>
      <button v-else class="composer__btn composer__btn--stop" @click="stop">停止</button>
    </view>

    <view v-if="historyOpen" class="history-mask" @click="historyOpen = false">
      <view class="history-panel" @click.stop>
        <view class="history-panel__head">
          <text class="history-panel__title">🕘 会话历史</text>
          <text class="history-panel__close" @click="historyOpen = false">关闭</text>
        </view>
        <text class="history-panel__sub">同一会话会记住上文，可连续追问；点一条可恢复对话（仅显示本设备的记录）。</text>
        <view v-if="historyLoading" class="history-empty">加载中…</view>
        <view v-else-if="historyError" class="history-empty">
          {{ historyError }}
          <text class="history-retry" @click="loadConversations">重试</text>
        </view>
        <view v-else-if="!conversations.length" class="history-empty">还没有历史会话，先问问小导游吧。</view>
        <view v-else class="history-list">
          <view
            v-for="item in conversations"
            :key="item.conversation_id"
            class="history-item"
            :class="{ 'history-item--active': item.conversation_id === conversationId }"
            @click="resumeConversation(item)"
          >
            <text class="history-item__title">{{ item.title }}</text>
            <text class="history-item__meta">{{ item.turns }} 问 · {{ (item.last_time || '').slice(5, 16) }}{{ item.spot_name ? ` · ${item.spot_name}` : '' }}</text>
          </view>
        </view>
      </view>
    </view>
  </view>
</template>

<script setup>
import { computed, reactive, ref } from 'vue'
import { onHide, onLoad, onUnload } from '@dcloudio/uni-app'
import { fetchAiConversation, fetchAiConversations, fetchAiWelcome } from '../../api/index.js'
import { BASE_URL } from '../../utils/request.js'
import { getDeviceId } from '../../utils/device.js'
import { createPcmRecorder, speakText, stopSpeaking, transcribePcm } from '../../utils/voice.js'

const spotId = ref(0)
const welcome = reactive({ site_name: '', welcome_text: '正在准备…', suggested_questions: [] })
const messages = ref([])
const question = ref('')
const streaming = ref(false)
const recording = ref(false)
const transcribing = ref(false)
const voiceHint = ref('')
const speakingKey = ref('')
const conversationId = ref('')
const historyOpen = ref(false)
const historyLoading = ref(false)
const historyError = ref('')
const conversations = ref([])
const VOICE_GUIDE_KEY = 'haisi_voice_guide_v1'
const voiceGuide = ref(false)
let stoppedByUser = false

const turnCount = computed(() => messages.value.filter((item) => item.role === 'user').length)

let controller = null
let requestTask = null
let recorder = null
let recordTimer = null
let recordStartedAt = 0
const RECORD_LIMIT_SECONDS = 15

async function loadWelcome() {
  try {
    const data = await fetchAiWelcome(spotId.value || undefined)
    Object.assign(welcome, data)
    uni.setNavigationBarTitle({ title: data.spot_name ? `AI · ${data.spot_name}` : 'AI 小导游' })
  } catch (error) {
    welcome.welcome_text = error?.message || '欢迎语加载失败，仍然可以直接提问'
  }
}

async function loadConversations() {
  historyLoading.value = true
  historyError.value = ''
  try {
    const data = await fetchAiConversations({ page_size: 20 }, { showError: false })
    conversations.value = data.list || []
  } catch (error) {
    historyError.value = error?.message || '历史会话加载失败'
  } finally {
    historyLoading.value = false
  }
}

function openHistory() {
  historyOpen.value = true
  loadConversations()
}

function toggleVoiceGuide() {
  if (recording.value || transcribing.value) {
    uni.showToast({ title: '请先结束当前语音输入', icon: 'none' })
    return
  }
  voiceGuide.value = !voiceGuide.value
  try {
    localStorage.setItem(VOICE_GUIDE_KEY, voiceGuide.value ? '1' : '0')
  } catch {
    // 本地存储不可用时仅本次会话生效
  }
  if (voiceGuide.value) {
    voiceHint.value = '语音导游已开启：点「说话」开始录音，识别后自动发送并朗读回答'
    uni.showToast({ title: 'AI 语音导游模式已开启', icon: 'none' })
  } else {
    stopSpeaking()
    speakingKey.value = ''
    voiceHint.value = '已关闭语音导游模式，可继续文字或语音提问'
    uni.showToast({ title: 'AI 语音导游模式已关闭', icon: 'none' })
  }
}

function newConversation() {
  if (recording.value || transcribing.value) {
    uni.showToast({ title: '请先结束语音输入', icon: 'none' })
    return
  }
  if (streaming.value) stop()
  stopSpeaking()
  speakingKey.value = ''
  conversationId.value = ''
  messages.value = []
  historyOpen.value = false
  uni.showToast({ title: '已开启新会话', icon: 'none' })
}

async function resumeConversation(item) {
  if (streaming.value || recording.value || transcribing.value) {
    uni.showToast({ title: '请先等待当前回答结束或停止录音', icon: 'none' })
    return
  }
  historyLoading.value = true
  historyError.value = ''
  try {
    const data = await fetchAiConversation(item.conversation_id, { showError: false })
    stopSpeaking()
    speakingKey.value = ''
    conversationId.value = data.conversation_id || item.conversation_id
    const loaded = []
    ;(data.messages || []).forEach((message) => {
      loaded.push({ role: 'user', content: message.question })
      loaded.push({
        role: 'assistant',
        content: message.answer || '',
        pending: false,
        error: message.error ? '（这一轮当时未完整生成，以上为已保存内容）' : '',
        citations: message.citations || [],
        boundary: message.boundary || [],
        logId: message.id
      })
    })
    messages.value = loaded
    if ((data.spot_id || 0) !== spotId.value) {
      spotId.value = data.spot_id || 0
      loadWelcome()
    }
    historyOpen.value = false
  } catch (error) {
    historyError.value = error?.message || '会话加载失败'
  } finally {
    historyLoading.value = false
  }
}

function useSuggestion(text) {
  question.value = text
  send()
}

function readMessage(msg, index) {
  const key = `msg-${index}`
  if (speakingKey.value === key) {
    stopSpeaking()
    speakingKey.value = ''
    return
  }
  speakingKey.value = key
  speakText(msg.content, {
    onEnd: () => {
      if (speakingKey.value === key) speakingKey.value = ''
    },
    onError: (message) => {
      if (speakingKey.value === key) speakingKey.value = ''
      uni.showToast({ title: String(message || '朗读失败').slice(0, 40), icon: 'none' })
    }
  })
}

function clearRecordTimer() {
  if (recordTimer) {
    clearInterval(recordTimer)
    recordTimer = null
  }
}

async function startRecording() {
  if (recording.value || transcribing.value || streaming.value) return
  voiceHint.value = ''
  stopSpeaking()
  speakingKey.value = ''
  try {
    recorder = await createPcmRecorder()
  } catch (error) {
    uni.showToast({ title: String(error?.message || '无法开始录音').slice(0, 40), icon: 'none' })
    return
  }
  recording.value = true
  recordStartedAt = Date.now()
  voiceHint.value = `录音中 0s / ${RECORD_LIMIT_SECONDS}s，再点一次「结束」`
  recordTimer = setInterval(() => {
    const seconds = Math.min(
      RECORD_LIMIT_SECONDS,
      Math.floor((Date.now() - recordStartedAt) / 1000)
    )
    voiceHint.value = `录音中 ${seconds}s / ${RECORD_LIMIT_SECONDS}s，再点一次「结束」`
    if (seconds >= RECORD_LIMIT_SECONDS) finishRecording()
  }, 500)
}

async function finishRecording() {
  if (!recording.value) return
  recording.value = false
  clearRecordTimer()
  const current = recorder
  recorder = null
  if (!current) return
  let pcm = null
  try {
    pcm = await current.stop()
  } catch (error) {
    voiceHint.value = '录音失败，请重试或用键盘输入'
    return
  }
  if (!pcm || pcm.length < 3200) {
    voiceHint.value = '说话时间太短，请多说几秒再试'
    return
  }
  transcribing.value = true
  voiceHint.value = '正在识别语音…'
  let recognized = ''
  try {
    const text = await transcribePcm(pcm)
    if (text) {
      question.value = text
      recognized = text
      voiceHint.value = voiceGuide.value
        ? '识别完成，正在自动发送给 AI 小导游…'
        : '识别完成，可修改后点「发送」'
    } else {
      voiceHint.value = '没有听清，请再说一次'
    }
  } catch (error) {
    voiceHint.value = error?.message || '语音识别失败，请改用键盘输入'
    uni.showToast({ title: String(voiceHint.value).slice(0, 40), icon: 'none' })
  } finally {
    transcribing.value = false
  }
  if (recognized && voiceGuide.value) {
    await send()
  }
}

function toggleMic() {
  if (transcribing.value) return
  if (!recording.value) {
    startRecording()
    return
  }
  finishRecording()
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
  if (frame.event === 'meta') {
    assistant.citations = Array.isArray(payload.citations) ? payload.citations : []
    assistant.spotName = payload.spot_name || ''
    if (payload.conversation_id) conversationId.value = payload.conversation_id
  } else if (frame.event === 'delta') {
    assistant.content += payload.content || ''
  } else if (frame.event === 'done') {
    assistant.pending = false
    assistant.logId = payload.log_id
    assistant.boundary = Array.isArray(payload.boundary) ? payload.boundary : []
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
  if (!text || streaming.value || recording.value || transcribing.value) return

  stopSpeaking()
  speakingKey.value = ''
  stoppedByUser = false
  messages.value.push({ role: 'user', content: text })
  const assistant = reactive({
    role: 'assistant',
    content: '',
    pending: true,
    error: '',
    citations: [],
    boundary: []
  })
  messages.value.push(assistant)
  question.value = ''
  streaming.value = true

  const payload = { question: text, stream: true }
  if (spotId.value) payload.spot_id = spotId.value
  if (conversationId.value) payload.conversation_id = conversationId.value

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
  if (voiceGuide.value && !stoppedByUser && !assistant.error && assistant.content) {
    const index = messages.value.indexOf(assistant)
    if (index >= 0) {
      voiceHint.value = 'AI 回答完成，正在为你自动朗读…'
      readMessage(assistant, index)
    }
  }
}

function stop() {
  stoppedByUser = true
  if (controller) controller.abort()
  if (requestTask) requestTask.abort()
  streaming.value = false
  const last = messages.value[messages.value.length - 1]
  if (last && last.role === 'assistant') last.pending = false
  uni.showToast({ title: '已停止，保留已生成内容', icon: 'none' })
}

onLoad((query) => {
  spotId.value = Number(query?.spot_id || 0)
  try {
    voiceGuide.value = localStorage.getItem(VOICE_GUIDE_KEY) === '1'
  } catch {
    voiceGuide.value = false
  }
  loadWelcome()
})

onUnload(() => {
  if (controller) controller.abort()
  if (requestTask) requestTask.abort()
  clearRecordTimer()
  if (recorder) {
    recorder.cancel()
    recorder = null
  }
  recording.value = false
  stopSpeaking()
})

onHide(() => {
  clearRecordTimer()
  if (recorder) {
    recorder.cancel()
    recorder = null
  }
  recording.value = false
  stopSpeaking()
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

.msg__tools {
  display: flex;
  justify-content: flex-end;
  margin-top: 2px;
}

.msg__read {
  color: #e76f51;
  font-size: 12px;
  font-weight: 700;
}

.msg__source {
  display: block;
  margin-top: 4px;
  padding-top: 4px;
  border-top: 1px dashed #e5e0d5;
  color: #8a8f98;
  font-size: 11px;
  line-height: 1.5;
}

.msg__guard {
  display: block;
  margin-top: 2px;
  color: #1f7a6e;
  font-size: 11px;
  font-weight: 700;
  line-height: 1.5;
}

.voice-tip {
  position: fixed;
  left: 12px;
  right: 12px;
  bottom: 76px;
  z-index: 2;
  padding: 8px 12px;
  background: #fff7e6;
  border-radius: 10px;
  color: #8a5a12;
  font-size: 12px;
  line-height: 1.5;
  box-shadow: 0 4px 12px rgba(11, 60, 93, 0.08);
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

.composer__mic {
  margin: 0;
  padding: 0 10px;
  height: 44px;
  line-height: 44px;
  border-radius: 10px;
  background: #eef4f1;
  color: #1f7a6e;
  font-size: 13px;
  font-weight: 700;
  border: 1px solid #cfe3dc;
}

.composer__mic.is-recording {
  background: #e76f51;
  color: #fff;
  border-color: #e76f51;
}

.composer__mic[disabled],
.composer__btn[disabled] {
  opacity: 0.55;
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

.session-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 6px 10px;
  margin-top: 12px;
  padding-top: 10px;
  border-top: 1px solid #ece7db;
}

.session-bar__state {
  flex: 1;
  min-width: 160px;
  color: #6b7280;
  font-size: 11px;
  line-height: 1.5;
}

.session-bar__actions {
  display: flex;
  gap: 8px;
}

.session-bar__btn {
  padding: 5px 10px;
  border-radius: 999px;
  background: #eef4f1;
  color: #0b3c5d;
  font-size: 12px;
  font-weight: 700;
}

.history-mask {
  position: fixed;
  inset: 0;
  z-index: 1000;
  display: flex;
  align-items: flex-end;
  justify-content: center;
  background: rgba(11, 32, 45, 0.55);
}

.history-panel {
  width: 100%;
  max-height: 72vh;
  padding: 18px 18px 26px;
  box-sizing: border-box;
  border-radius: 20px 20px 0 0;
  background: #fffdf9;
  display: flex;
  flex-direction: column;
  gap: 8px;
  overflow-y: auto;
}

.history-panel__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.history-panel__title {
  color: #0b3c5d;
  font-size: 17px;
  font-weight: 700;
}

.history-panel__close {
  color: #6b7280;
  font-size: 13px;
  padding: 4px 6px;
}

.history-panel__sub {
  color: #9ca3af;
  font-size: 11px;
  line-height: 1.6;
}

.history-empty {
  padding: 26px 0;
  color: #9ca3af;
  font-size: 13px;
  text-align: center;
}

.history-retry {
  color: #1f7a6e;
  font-weight: 700;
}

.history-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.history-item {
  padding: 11px 12px;
  border: 1px solid #ece7db;
  border-radius: 12px;
  background: #fff;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.history-item--active {
  border-color: #1f7a6e;
  background: #eef4f1;
}

.history-item__title {
  color: #0b3c5d;
  font-size: 14px;
  font-weight: 700;
  line-height: 1.5;
  overflow: hidden;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
}

.history-item__meta {
  color: #9ca3af;
  font-size: 11px;
}
.guide-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-top: 12px;
  padding: 11px 12px;
  border-radius: 12px;
  background: #f7f3ea;
  border: 1px solid #e9e1d1;
}
.guide-bar--on {
  background: linear-gradient(135deg, #0b3c5d, #1f7a6e);
  border-color: #1f7a6e;
}
.guide-bar__body {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 3px;
}
.guide-bar__title {
  color: #0b3c5d;
  font-size: 13px;
  font-weight: 700;
}
.guide-bar__sub {
  color: #7c8791;
  font-size: 11px;
  line-height: 1.55;
}
.guide-bar--on .guide-bar__title {
  color: #f8dc9d;
}
.guide-bar--on .guide-bar__sub {
  color: #d6e9e3;
}
.guide-bar__btn {
  flex-shrink: 0;
  padding: 6px 12px;
  border-radius: 999px;
  background: #0b3c5d;
  color: #f7f3ea;
  font-size: 12px;
  font-weight: 700;
}
.guide-bar--on .guide-bar__btn {
  background: #f8dc9d;
  color: #3c2b12;
}
</style>
