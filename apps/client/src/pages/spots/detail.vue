<!--
  pages/spots/detail.vue：点位详情。

  职责：展示点位封面、简介、讲解词、所属路线；收藏/取消收藏；跳去盖章；跳去问 AI。
  依赖：api/index.js 的 fetchSpotDetail/addFavorite/removeFavorite；config/routes.js 的 findRouteBySpot。
  路由参数：id（点位 id）。
-->
<template>
  <view class="page">
    <view v-if="state === 'loading'" class="tip">加载中…</view>
    <view v-else-if="state === 'error'" class="tip tip--error">
      <text>{{ errorText }}</text>
      <text class="tip__retry" @click="load">重试</text>
    </view>

    <template v-else>
      <view v-if="offlineMode" class="offline-banner">
        📥 离线研学包 · 正在展示 {{ offlineSavedAt }} 下载的讲解词与点位资料；打卡、AI、小测需联网
      </view>
      <image class="cover" :src="spot.image" mode="aspectFill" />
      <view class="head">
        <text class="title">{{ spot.name }}</text>
        <text class="meta">{{ spot.district }} · {{ spot.category }}</text>
        <text class="summary">{{ spot.summary }}</text>
        <view class="lang-row">
          <text v-for="item in GUIDE_LANGS" :key="item.key" class="lang-chip" :class="{ 'lang-chip--on': lang === item.key }" @click="changeLang(item.key)">{{ item.label }}</text>
        </view>
      </view>

      <view v-if="lang === 'nan' && nanPhrases.length" class="nan-card">
        <text class="nan-card__title">闽南语文化词卡 · 试读</text>
        <text class="nan-card__hint">罗马字为通行白话字拼写提示，仅作读音参考；语音由设备浏览器尝试朗读，正式录音版待补充。</text>
        <view v-for="(phrase, index) in nanPhrases" :key="index" class="nan-row">
          <view class="nan-text"><text class="nan-roman">{{ phrase.roman }}</text><text class="nan-zh">{{ phrase.zh }}</text></view>
          <text class="nan-read" @click="readNanPhrase(phrase)">🔊 试读</text>
        </view>
      </view>

      <view v-if="route" class="route-pill" :style="{ borderColor: route.accent }">
        <text class="route-pill__label">所属路线</text>
        <text class="route-pill__name">{{ route.title }}</text>
        <text class="route-pill__mission">{{ route.mission }}</text>
      </view>

      <view class="info">
        <view class="info__row"><text class="info__k">开放时间</text><text class="info__v">{{ spot.open_time }}</text></view>
        <view class="info__row"><text class="info__k">门票</text><text class="info__v">{{ spot.ticket }}</text></view>
        <view class="info__row"><text class="info__k">地址</text><text class="info__v">{{ spot.address }}</text></view>
      </view>

      <view class="map-entry" @click="goMap">
        <text class="map-entry__text">🗺 打开研学地图：看我的位置 ↔ {{ spot.name }}</text>
        <text class="map-entry__go">位置与路线 ›</text>
      </view>

      <view class="section">
        <text class="section__title">讲解词 · {{ guides.length }} 条</text>
        <view v-if="guides.length" class="guide-tools">
          <view class="guide-tools__play" :class="{ 'guide-tools__play--on': continuous }" @click="toggleContinuous">
            {{ continuous ? '⏹ 停止连播' : '▶ 连续播放' }}
          </view>
          <view class="guide-tools__rates">
            <text class="guide-tools__label">倍速</text>
            <text
              v-for="item in RATE_OPTIONS"
              :key="item"
              class="rate-chip"
              :class="{ 'rate-chip--on': rate === item }"
              @click="changeRate(item)"
            >{{ item }}x</text>
          </view>
        </view>
        <text v-if="continuous" class="guide-tools__hint">连续播放中 · 自动播下一段 · 当前 {{ currentGuideNo > 0 ? currentGuideNo : 1 }}/{{ guides.length }}</text>
        <view v-for="guide in guides" :key="guide.id" class="guide" :class="{ 'guide--playing': speakingKey === `guide-${guide.id}` }">
          <view class="guide__head">
            <text class="guide__title">{{ guide.title }}</text>
            <text v-if="speakingKey === `guide-${guide.id}`" class="guide__live">▶ 正在讲解</text>
          </view>
          <text class="guide__content">{{ guide.content }}</text>
          <view class="guide__foot">
            <text class="guide__source">来源：{{ guide.source || '公开资料' }}</text>
            <text class="guide__read" @click="readGuide(guide)">
              {{ speakingKey === `guide-${guide.id}` ? '停止朗读' : '🔊 朗读' }}
            </text>
          </view>
        </view>
        <text v-if="!guides.length" class="empty">这个点位还没有讲解词。</text>
      </view>

      <view class="quiz-entry" @click="goQuiz">
        <view class="quiz-entry__body">
          <text class="quiz-entry__title">📝 研学小测 · AI 出题</text>
          <text class="quiz-entry__sub">根据本点位讲解词生成 3 道单选题，巩固今天的收获</text>
        </view>
        <text class="quiz-entry__go">去挑战 ›</text>
      </view>

      <view class="desc">
        <text class="section__title">详细介绍</text>
        <text class="desc__text">{{ spot.description }}</text>
      </view>

      <view class="actions">
        <button class="btn btn--ghost" @click="toggleFavorite">
          {{ favorite ? '已收藏' : '收藏' }}
        </button>
        <button class="btn btn--ghost" @click="goAi">问 AI</button>
        <button class="btn btn--ghost" @click="goAr">AR 实景</button>
        <button class="btn btn--primary" @click="goCheckin">到这里盖章</button>
      </view>
    </template>
  </view>
</template>

<script setup>
import { computed, ref } from 'vue'
import { onHide, onLoad, onShow, onUnload } from '@dcloudio/uni-app'
import { addFavorite, fetchSpotDetail, removeFavorite } from '../../api/index.js'
import { findRouteBySpot } from '../../config/routes.js'
import { GUIDE_LANGS, getGuideTranslation } from '../../content/guideTranslations.js'
import { getOfflineSpotDetail, readOfflinePack } from '../../utils/offlinePack.js'
import { speakText, stopSpeaking } from '../../utils/voice.js'

const spotId = ref(0)
const spot = ref({})
const guides = ref([])
const favorite = ref(false)
const route = ref(null)
const state = ref('loading')
const errorText = ref('')
const offlineMode = ref(false)
const offlineSavedAt = ref('')
const baseSpot = ref(null)
const baseGuides = ref([])
const lang = ref('zh')
const nanPhrases = ref([])
const speechLang = computed(() => (lang.value === 'en' ? 'en-US' : 'zh-CN'))
const speakingKey = ref('')
const continuous = ref(false)
const rate = ref(1)
const RATE_OPTIONS = [1, 1.25, 1.5]
let readToken = 0

const currentGuideIndex = computed(() =>
  guides.value.findIndex((guide) => `guide-${guide.id}` === speakingKey.value)
)
const currentGuideNo = computed(() => currentGuideIndex.value + 1)

function applyLanguage() {
  if (!baseSpot.value) return
  const tr = getGuideTranslation(baseSpot.value.name)
  if (lang.value === 'en') {
    if (tr && tr.en) {
      spot.value = { ...baseSpot.value, name: tr.en.name, summary: tr.en.summary, description: tr.en.description }
      guides.value = tr.en.guides.map((guide, index) => ({
        ...guide,
        id: `en-${baseSpot.value.id}-${index}`,
        source: 'English guide',
        title: guide.title,
        content: guide.content
      }))
      nanPhrases.value = []
      uni.setNavigationBarTitle({ title: tr.en.name })
      return
    }
    uni.showToast({ title: '该点位英文导览即将上线，已切回中文', icon: 'none' })
    lang.value = 'zh'
  }
  spot.value = baseSpot.value
  guides.value = baseGuides.value
  nanPhrases.value = lang.value === 'nan' && tr && tr.nan ? tr.nan : []
  if (lang.value === 'nan' && !nanPhrases.value.length) {
    uni.showToast({ title: '该点位闽南语词卡即将上线，已切回中文', icon: 'none' })
    lang.value = 'zh'
  }
  uni.setNavigationBarTitle({ title: baseSpot.value.name })
}

function changeLang(next) {
  if (next === lang.value) return
  stopReading()
  lang.value = next
  applyLanguage()
}

function readNanPhrase(phrase) {
  stopReading()
  speakingKey.value = ''
  speakText(phrase.zh, {
    lang: 'nan-TW',
    onEnd: () => {},
    onError: () => uni.showToast({ title: '当前设备没有闽南语语音，可跟读罗马字；正式录音版待补充', icon: 'none' })
  })
}

function stopReading() {
  readToken += 1
  continuous.value = false
  stopSpeaking()
  speakingKey.value = ''
}

function playGuideAt(index) {
  const guide = guides.value[index]
  if (!guide) return
  readToken += 1
  const token = readToken
  const key = `guide-${guide.id}`
  speakingKey.value = key
  speakText(guide.content, {
    rate: rate.value,
    lang: speechLang.value,
    onEnd: () => {
      if (token !== readToken || speakingKey.value !== key) return
      if (continuous.value && index + 1 < guides.value.length) {
        playGuideAt(index + 1)
        return
      }
      if (continuous.value) {
        continuous.value = false
        uni.showToast({ title: '全部讲解已连续播完', icon: 'none' })
      }
      speakingKey.value = ''
    },
    onError: (message) => {
      if (token !== readToken) return
      continuous.value = false
      speakingKey.value = ''
      uni.showToast({ title: String(message || '朗读失败').slice(0, 40), icon: 'none' })
    }
  })
}

function toggleContinuous() {
  if (continuous.value) {
    stopReading()
    return
  }
  if (!guides.value.length) return
  continuous.value = true
  const start = currentGuideIndex.value >= 0 ? currentGuideIndex.value : 0
  playGuideAt(start)
}

function changeRate(value) {
  if (rate.value === value) return
  rate.value = value
  if (speakingKey.value && currentGuideIndex.value >= 0) {
    playGuideAt(currentGuideIndex.value)
  }
}

async function load() {
  state.value = 'loading'
  try {
    // 失败交给页内错误态展示，避免与错误卡片重复 toast
    const data = await fetchSpotDetail(spotId.value, { showError: false })
    baseSpot.value = data
    baseGuides.value = data.guides || []
    favorite.value = Boolean(data.is_favorite)
    // 路线按名称匹配：主键是自增值，换机器重新导入后 id 会变
    route.value = findRouteBySpot(data.name) || null
    offlineMode.value = false
    state.value = 'ok'
    applyLanguage()
  } catch (error) {
    const cached = getOfflineSpotDetail(spotId.value)
    if (cached) {
      baseSpot.value = cached
      baseGuides.value = cached.guides || []
      favorite.value = Boolean(cached.is_favorite)
      route.value = findRouteBySpot(cached.name) || null
      offlineMode.value = true
      offlineSavedAt.value = readOfflinePack()?.savedAt || '之前'
      state.value = 'ok'
      applyLanguage()
      return
    }
    state.value = 'error'
    errorText.value = error?.message || '加载失败'
  }
}

async function toggleFavorite() {
  try {
    if (favorite.value) {
      await removeFavorite(spotId.value)
      favorite.value = false
      uni.showToast({ title: '已取消收藏', icon: 'none' })
    } else {
      await addFavorite(spotId.value)
      favorite.value = true
      uni.showToast({ title: '已收藏到护照', icon: 'none' })
    }
  } catch {
    // 错误提示已由 request.js 统一 toast
  }
}

function goCheckin() {
  uni.navigateTo({ url: `/pages/checkin/checkin?id=${spotId.value}` })
}

function goAi() {
  uni.navigateTo({ url: `/pages/ai/chat?spot_id=${spotId.value}` })
}

function goQuiz() {
  stopReading()
  uni.navigateTo({ url: `/pages/quiz/quiz?spot_id=${spotId.value}` })
}

function goAr() {
  if (typeof window !== 'undefined' && window.location) {
    stopReading()
    window.location.href = `/static/ar/index.html?spot_id=${spotId.value}`
    return
  }
  uni.showToast({ title: '请在手机 H5 中打开 AR 实景', icon: 'none' })
}

function goMap() {
  if (typeof window !== 'undefined' && window.location) {
    stopReading()
    window.location.href = `/static/map/index.html?spot_id=${spotId.value}`
    return
  }
  uni.showToast({ title: '请在手机 H5 中打开研学地图', icon: 'none' })
}

function readGuide(guide) {
  const key = `guide-${guide.id}`
  if (speakingKey.value === key) {
    readToken += 1
    continuous.value = false
    stopSpeaking()
    speakingKey.value = ''
    return
  }
  const index = guides.value.findIndex((item) => item.id === guide.id)
  if (index >= 0) {
    // 手动点另一条讲解的单段“朗读”时退出连播，避免读完后又自动播后续段落
    continuous.value = false
    playGuideAt(index)
  }
}

onLoad((query) => {
  spotId.value = Number(query?.id || 0)
  load()
})

// 首次显示由 onLoad 触发；从盖章/AI 等子页返回时再刷新一次收藏态
let shownOnce = false
onShow(() => {
  if (!shownOnce) {
    shownOnce = true
    return
  }
  if (spotId.value) load()
})

onUnload(() => {
  stopReading()
})

onHide(() => {
  stopReading()
})
</script>

<style scoped>
.page {
  min-height: 100vh;
  padding-bottom: 110px;
  background: #f7f3ea;
}

.tip {
  margin: 40px 20px;
  padding: 18px;
  background: #fff;
  border-radius: 14px;
  color: #4b5563;
  font-size: 14px;
}

.tip--error {
  border: 1px solid #f3b5ad;
  background: #fff5f4;
  display: flex;
  justify-content: space-between;
}

.tip__retry {
  color: #e76f51;
  font-weight: 700;
}

.cover {
  width: 100%;
  height: 220px;
  background: #e5e0d5;
}

.head {
  padding: 18px 20px 6px;
}

.title {
  display: block;
  color: #0b3c5d;
  font-size: 26px;
  font-weight: 700;
  font-family: "Songti SC", serif;
}

.meta {
  display: block;
  margin-top: 6px;
  color: #2a9d8f;
  font-size: 13px;
}

.summary {
  display: block;
  margin-top: 12px;
  color: #4b5563;
  font-size: 14px;
  line-height: 1.8;
}

.route-pill {
  margin: 14px 20px 0;
  padding: 12px 14px;
  background: #fff;
  border: 1px solid #e5e0d5;
  border-left-width: 4px;
  border-radius: 12px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.route-pill__label {
  color: #9ca3af;
  font-size: 11px;
  letter-spacing: 0.1em;
}

.route-pill__name {
  color: #0b3c5d;
  font-size: 16px;
  font-weight: 700;
}

.route-pill__mission {
  color: #6b7280;
  font-size: 12px;
  line-height: 1.6;
}

.info {
  margin: 16px 20px 0;
  padding: 6px 14px;
  background: #fff;
  border-radius: 12px;
}

.info__row {
  display: flex;
  gap: 12px;
  padding: 10px 0;
  border-bottom: 1px solid #f1ece1;
}

.info__row:last-child {
  border-bottom: none;
}

.info__k {
  width: 72px;
  color: #9ca3af;
  font-size: 13px;
  flex-shrink: 0;
}

.info__v {
  color: #374151;
  font-size: 13px;
  line-height: 1.6;
}

.map-entry {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 14px 20px 0;
  padding: 12px 14px;
  border-radius: 12px;
  background: #eef4f1;
  border: 1px solid #cfe3dc;
}

.map-entry__text {
  flex: 1;
  min-width: 0;
  color: #0b3c5d;
  font-size: 13px;
  font-weight: 700;
  line-height: 1.5;
}

.map-entry__go {
  flex-shrink: 0;
  color: #1f7a6e;
  font-size: 12px;
  font-weight: 700;
}

.section {
  margin: 18px 20px 0;
}

.section__title {
  display: block;
  color: #0b3c5d;
  font-size: 16px;
  font-weight: 700;
  margin-bottom: 10px;
}

.guide-tools {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 8px;
}

.guide-tools__play {
  padding: 6px 12px;
  border-radius: 999px;
  background: #0b3c5d;
  color: #f7f3ea;
  font-size: 12px;
  font-weight: 700;
}

.guide-tools__play--on {
  background: #e76f51;
}

.guide-tools__rates {
  display: flex;
  align-items: center;
  gap: 6px;
}

.guide-tools__label {
  color: #9ca3af;
  font-size: 11px;
}

.rate-chip {
  padding: 3px 8px;
  border-radius: 999px;
  background: #fff;
  border: 1px solid #e5e0d5;
  color: #4b5563;
  font-size: 12px;
  font-weight: 700;
}

.rate-chip--on {
  background: #1f7a6e;
  border-color: #1f7a6e;
  color: #fff;
}

.guide-tools__hint {
  display: block;
  margin-bottom: 8px;
  color: #1f7a6e;
  font-size: 11px;
}

.guide {
  padding: 14px;
  background: #fff;
  border-radius: 12px;
  margin-bottom: 10px;
}

.guide--playing {
  background: #fffaf5;
  box-shadow: 0 0 0 2px rgba(231, 111, 81, 0.25);
}

.guide__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.guide__live {
  flex-shrink: 0;
  color: #e76f51;
  font-size: 11px;
  font-weight: 700;
}

.guide__title {
  display: block;
  color: #0b3c5d;
  font-size: 15px;
  font-weight: 700;
}

.guide__content {
  display: block;
  margin-top: 8px;
  color: #4b5563;
  font-size: 14px;
  line-height: 1.85;
}

.guide__source {
  color: #9ca3af;
  font-size: 11px;
}

.guide__foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 8px;
}

.guide__read {
  color: #e76f51;
  font-size: 12px;
  font-weight: 700;
}

.empty {
  color: #9ca3af;
  font-size: 13px;
}

.quiz-entry {
  display: flex;
  align-items: center;
  gap: 10px;
  margin: 18px 20px 0;
  padding: 14px;
  border-radius: 14px;
  background: linear-gradient(135deg, #0b3c5d, #1f7a6e);
}

.quiz-entry__body {
  flex: 1;
  min-width: 0;
}

.quiz-entry__title {
  display: block;
  color: #f7f3ea;
  font-size: 15px;
  font-weight: 700;
}

.quiz-entry__sub {
  display: block;
  margin-top: 4px;
  color: #cfe3dc;
  font-size: 12px;
  line-height: 1.5;
}

.quiz-entry__go {
  flex-shrink: 0;
  color: #e9c46a;
  font-size: 13px;
  font-weight: 700;
}

.desc {
  margin: 18px 20px 0;
}

.desc__text {
  display: block;
  padding: 14px;
  background: #fff;
  border-radius: 12px;
  color: #4b5563;
  font-size: 14px;
  line-height: 1.85;
}

.actions {
  position: fixed;
  left: 16px;
  right: 16px;
  bottom: 16px;
  display: flex;
  gap: 8px;
}

.btn {
  flex: 1;
  margin: 0;
  padding: 0;
  height: 46px;
  line-height: 46px;
  border-radius: 12px;
  font-size: 13.5px;
  font-weight: 700;
  border: none;
}

.btn--primary {
  background: #0b3c5d;
  color: #f7f3ea;
}

.btn--ghost {
  background: #ffffff;
  color: #0b3c5d;
  border: 1px solid #d8d2c4;
}
.offline-banner {
  margin-bottom: 10px;
  padding: 9px 12px;
  border-radius: 12px;
  background: #fff7e6;
  border: 1px solid #ecd4a6;
  color: #8a5a1f;
  font-size: 11.5px;
  line-height: 1.6;
}
.lang-row { display: flex; gap: 6px; margin-top: 9px; }
.lang-chip { padding: 4px 11px; border-radius: 999px; background: #f4efe4; color: #6b5b47; font-size: 11.5px; font-weight: 700; }
.lang-chip--on { background: #0b3c5d; color: #f7f3ea; }
.nan-card { margin-top: 10px; padding: 13px; border-radius: 14px; background: #fff7e6; border: 1px solid #ead6ae; }
.nan-card__title { display: block; color: #8a5a2a; font-size: 13.5px; font-weight: 700; }
.nan-card__hint { display: block; margin-top: 4px; color: #917752; font-size: 10.5px; line-height: 1.6; }
.nan-row { display: flex; align-items: center; gap: 8px; margin-top: 8px; padding-top: 7px; border-top: 1px dashed #e6d4b4; }
.nan-text { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
.nan-roman { color: #5d452a; font-size: 12px; font-style: italic; word-break: break-word; }
.nan-zh { color: #79664e; font-size: 11.5px; }
.nan-read { flex-shrink: 0; padding: 5px 9px; border-radius: 999px; background: #fff; border: 1px solid #dcc29b; color: #8a5a2a; font-size: 11px; font-weight: 700; }
</style>
