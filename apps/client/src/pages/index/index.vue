<!--
  pages/index/index.vue：学生端首页（研学路线）。

  职责：拉取上架点位，按 config/routes.js 的三条主题线路分组展示；顶部显示当前设备昵称与
  已盖章数；底部提供「去盖章 / 问 AI / 我的护照」入口。
  依赖：api/index.js 的 fetchSpots/fetchMe/fetchMyCheckins，config/routes.js 的 groupSpotsByRoute。
  状态约定：loading / error / 正常三态都要有可见反馈（答辩时会被问）。
-->
<template>
  <view class="page">
    <view class="hero">
      <text class="hero__eyebrow">刺桐寻宝 · 泉州世遗研学</text>
      <text class="hero__title">选一条路线，开始盖章</text>
      <view class="hero__stats">
        <view class="stat">
          <text class="stat__num">{{ nickname }}</text>
          <text class="stat__label">当前同学</text>
        </view>
        <view class="stat">
          <text class="stat__num">{{ checkinCount }}</text>
          <text class="stat__label">已盖章</text>
        </view>
        <view class="stat">
          <text class="stat__num">{{ spots.length }}</text>
          <text class="stat__label">可研学点位</text>
        </view>
      </view>
      <view class="hero__actions">
        <view class="hero__action" @click="goMe">👤 我的研学</view>
        <view class="hero__action hero__action--gold" @click="openDemo">🎬 3 分钟演示</view>
      </view>
    </view>

    <view v-if="offlineMode" class="offline-banner">
      <text class="offline-banner__text">📥 当前网络不可用，正在展示离线研学包（{{ offlineSavedAt }} 下载）· 仅可阅读点位与讲解词</text>
      <text class="offline-banner__link" @click="openOfflinePack">管理</text>
    </view>

    <view class="nearby">
      <view class="nearby__head">
        <view class="nearby__titles">
          <text class="nearby__title">📍 附近研学点</text>
          <text class="nearby__sub">{{ nearbySub }}</text>
        </view>
        <view class="nearby__btn" @click="locateNearby">
          {{ nearbyState === 'locating' ? '定位中…' : nearbyState === 'ready' ? '重新定位' : '找最近的点位' }}
        </view>
      </view>
      <view v-if="nearbyState === 'ready'" class="nearby__list">
        <view v-for="(item, index) in nearby" :key="item.id" class="nearby__item" @click="openSpot(item)">
          <text class="nearby__rank">{{ index + 1 }}</text>
          <view class="nearby__body">
            <text class="nearby__name">{{ item.name }}</text>
            <text class="nearby__meta">{{ item.district }} · {{ item.category }}</text>
          </view>
          <text class="nearby__dist">{{ item.distanceText }}</text>
        </view>
      </view>
      <text v-else-if="nearbyState === 'error'" class="nearby__error">{{ nearbyError }}</text>
      <view class="nearby__map" @click="openMap">
        <text class="nearby__map-text">🗺 打开研学地图：看我的位置 ↔ 全部 {{ spots.length }} 个点位</text>
        <text class="nearby__map-go">›</text>
      </view>
    </view>

    <view class="primary-grid">
      <view class="primary-card primary-card--task" @click="openTasks">
        <text class="primary-card__icon">🎯</text>
        <view class="primary-card__body">
          <text class="primary-card__title">做小组任务</text>
          <text class="primary-card__sub">邀请码加入 · 和同伴一起点亮路线</text>
        </view>
        <text class="primary-card__go">›</text>
      </view>
      <view class="primary-card" @click="openRoutePlan">
        <text class="primary-card__icon">🧭</text>
        <view class="primary-card__body">
          <text class="primary-card__title">AI 规划路线</text>
          <text class="primary-card__sub">按兴趣和时间 · 自动避开已打卡</text>
        </view>
        <text class="primary-card__go">›</text>
      </view>
    </view>
    <view class="more-toggle" @click="toolsOpen = !toolsOpen">
      <text>{{ toolsOpen ? '收起更多工具 ▴' : '更多工具：拍照识景 · 离线研学包 · 行前小测 · 问 AI ▾' }}</text>
    </view>
    <view v-if="toolsOpen" class="tools">
      <view class="tool" @click="openVision">
        <text class="tool__icon">📷</text>
        <text class="tool__title">拍照识景</text>
        <text class="tool__sub">拍一张认出点位</text>
      </view>
      <view class="tool" @click="openOfflinePack">
        <text class="tool__icon">📥</text>
        <text class="tool__title">离线研学包</text>
        <text class="tool__sub">出发前先下载</text>
      </view>
      <view class="tool" @click="goAi">
        <text class="tool__icon">🤖</text>
        <text class="tool__title">问 AI 小导游</text>
        <text class="tool__sub">语音 / 多轮 / 历史</text>
      </view>
      <view class="tool" @click="openPretrip">
        <text class="tool__icon">📝</text>
        <text class="tool__title">行前预习</text>
        <text class="tool__sub">先测一测再出发</text>
      </view>
    </view>

    <view v-if="state === 'loading'" class="tip">正在加载点位…</view>
    <view v-else-if="state === 'error'" class="tip tip--error">
      <text>{{ errorText }}</text>
      <text class="tip__retry" @click="load">重试</text>
    </view>
    <view v-else-if="!spots.length" class="tip">还没有上架点位，请老师先在教师端添加。</view>

    <view v-else class="routes">
      <view v-for="route in routes" :key="route.id" class="route" :style="{ borderColor: route.accent }">
        <view class="route__head">
          <view class="route__titles">
            <text class="route__title">{{ route.title }}</text>
            <text class="route__subtitle">{{ route.subtitle }}</text>
          </view>
          <view class="route__side">
            <text class="route__count">{{ route.spots.length }} 站</text>
            <text
              v-if="route.id !== 'more' && route.spots.length"
              class="route__map"
              @click.stop="openRouteMap(route)"
            >🗺 地图走这条线</text>
          </view>
        </view>

        <view class="route__mission">
          <text class="route__mission-label">小任务</text>
          <text class="route__mission-text">{{ route.mission }}</text>
        </view>

        <view class="spots">
          <view
            v-for="spot in route.spots"
            :key="spot.id"
            class="spot"
            @click="openSpot(spot)"
          >
            <image class="spot__cover" :src="spot.image" mode="aspectFill" />
            <view class="spot__body">
              <text class="spot__name">{{ spot.name }}</text>
              <text class="spot__meta">{{ spot.district }} · {{ spot.category }}</text>
              <text class="spot__summary">{{ spot.summary }}</text>
            </view>
            <text class="spot__arrow">›</text>
          </view>
        </view>

        <text class="route__tips">提示：{{ route.tips }}</text>
      </view>
    </view>

    <view class="quick">
      <view class="quick__item" @click="goMe">
        <text class="quick__icon">👤</text>
        <text class="quick__text">我的研学</text>
      </view>
      <view class="quick__item" @click="goAi">
        <text class="quick__icon">🤖</text>
        <text class="quick__text">问 AI 小导游</text>
      </view>
      <view class="quick__item" @click="openDemo">
        <text class="quick__icon">🎬</text>
        <text class="quick__text">演示模式</text>
      </view>
    </view>
  </view>
</template>

<script setup>
import { computed, ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import { fetchMe, fetchMyCheckins, fetchSpots } from '../../api/index.js'
import { groupSpotsByRoute } from '../../config/routes.js'
import { readOfflinePack } from '../../utils/offlinePack.js'

const spots = ref([])
const routes = computed(() => groupSpotsByRoute(spots.value))
const state = ref('loading')
const errorText = ref('')
const nickname = ref('研学同学')
const checkinCount = ref(0)
const nearbyState = ref('idle')
const nearby = ref([])
const nearbyError = ref('')
const offlineMode = ref(false)
const offlineSavedAt = ref('')
const toolsOpen = ref(false)

const nearbySub = computed(() => {
  if (nearbyState.value === 'locating') return '正在请求定位权限…'
  if (nearbyState.value === 'ready') return '按直线距离排序（WGS84，仅供参考）'
  return '开启定位，看看离你最近的 3 个研学点'
})

function toRadians(degree) {
  return (degree * Math.PI) / 180
}

/** 球面距离（米），与后端盖章半径用同一公式，前端只用于展示“附近点位”。 */
function haversine(lat1, lng1, lat2, lng2) {
  const R = 6371000
  const dLat = toRadians(lat2 - lat1)
  const dLng = toRadians(lng2 - lng1)
  const a =
    Math.sin(dLat / 2) * Math.sin(dLat / 2) +
    Math.cos(toRadians(lat1)) * Math.cos(toRadians(lat2)) * Math.sin(dLng / 2) * Math.sin(dLng / 2)
  return 2 * R * Math.asin(Math.min(1, Math.sqrt(a)))
}

function formatDistance(meters) {
  if (meters < 1000) return `${Math.round(meters)} 米`
  return `${(meters / 1000).toFixed(1)} 公里`
}

function locateNearby() {
  if (nearbyState.value === 'locating') return
  if (!spots.value.length) {
    uni.showToast({ title: '点位还没加载好，请稍候', icon: 'none' })
    return
  }
  nearbyState.value = 'locating'
  nearbyError.value = ''
  uni.getLocation({
    type: 'wgs84',
    success(res) {
      const lat = Number(res.latitude)
      const lng = Number(res.longitude)
      if (!Number.isFinite(lat) || !Number.isFinite(lng)) {
        nearbyState.value = 'error'
        nearbyError.value = '定位结果无效，请重试'
        return
      }
      const ranked = spots.value
        .filter((spot) => Number.isFinite(Number(spot.lat)) && Number.isFinite(Number(spot.lng)))
        .map((spot) => {
          const meters = haversine(lat, lng, Number(spot.lat), Number(spot.lng))
          return { ...spot, distance: meters, distanceText: formatDistance(meters) }
        })
        .sort((a, b) => a.distance - b.distance)
        .slice(0, 3)
      if (!ranked.length) {
        nearbyState.value = 'error'
        nearbyError.value = '暂无可用坐标的点位'
        return
      }
      nearby.value = ranked
      nearbyState.value = 'ready'
    },
    fail() {
      nearbyState.value = 'error'
      nearbyError.value = '定位不可用：请允许定位权限，并用 HTTPS（手机）或 localhost 打开页面后重试。'
    }
  })
}

// 递增请求序号：快速切换/重复触发时，晚到的旧响应直接丢弃，避免覆盖新结果
let reqSeq = 0

async function load() {
  const current = ++reqSeq
  state.value = 'loading'
  errorText.value = ''
  try {
    // showError:false —— 失败交给页内错误态，不额外弹 toast
    const data = await fetchSpots({ page_size: 50 }, { showError: false })
    if (current !== reqSeq) return
    spots.value = data.list
    offlineMode.value = false
    state.value = 'ok'
  } catch (error) {
    if (current !== reqSeq) return
    const pack = readOfflinePack()
    if (pack && Array.isArray(pack.spots) && pack.spots.length) {
      spots.value = pack.spots
      offlineMode.value = true
      offlineSavedAt.value = pack.savedAt || '之前'
      state.value = 'ok'
      return
    }
    state.value = 'error'
    errorText.value = error?.message || '加载失败，请检查网络'
  }
}

async function loadProfile() {
  try {
    const [me, mine] = await Promise.all([
      fetchMe({ showError: false }),
      fetchMyCheckins({ page_size: 50 }, { showError: false })
    ])
    nickname.value = me.nickname || '研学同学'
    // 「已盖章」按去重点位计，和护照页口径一致；重复盖章不重复计数
    checkinCount.value = new Set((mine.list || []).map((item) => item.spot_id)).size
  } catch {
    // 资料失败不影响首页主体：有离线包时回退到缓存摘要
    const pack = readOfflinePack()
    if (pack && pack.profile) {
      nickname.value = pack.profile.nickname || '研学同学'
      checkinCount.value = Number(pack.profile.checkinCount) || 0
      if (pack.spots && pack.spots.length) offlineMode.value = true
    }
  }
}

function openSpot(spot) {
  uni.navigateTo({ url: `/pages/spots/detail?id=${spot.id}` })
}

function goPassport() {
  uni.navigateTo({ url: '/pages/passport/passport' })
}

function goMe() {
  uni.navigateTo({ url: '/pages/me/me' })
}

function openDemo() {
  uni.navigateTo({ url: '/pages/demo/demo' })
}

function openPretrip() {
  uni.navigateTo({ url: '/pages/quiz/quiz?spot_id=83&kind=pretrip&pretrip_title=' + encodeURIComponent('行前预习小测') })
}

function goAi() {
  uni.navigateTo({ url: '/pages/ai/chat' })
}

function openMap() {
  if (typeof window !== 'undefined' && window.location) {
    window.location.href = '/static/map/index.html'
    return
  }
  uni.showToast({ title: '请在 H5 中打开研学地图', icon: 'none' })
}

function openRoutePlan() {
  uni.navigateTo({ url: '/pages/route/plan' })
}

function openVision() {
  uni.navigateTo({ url: '/pages/vision/vision' })
}

function openTasks() {
  uni.navigateTo({ url: '/pages/tasks/tasks' })
}

function openOfflinePack() {
  uni.navigateTo({ url: '/pages/offline/offline' })
}

function openRouteMap(route) {
  if (typeof window !== 'undefined' && window.location) {
    window.location.href = `/static/map/index.html?route=${encodeURIComponent(route.title)}`
    return
  }
  uni.showToast({ title: '请在 H5 中打开研学地图', icon: 'none' })
}

onShow(async () => {
  await load()
  await loadProfile()
})
</script>

<style scoped>
.page {
  min-height: 100vh;
  padding: 48px 20px 96px;
  box-sizing: border-box;
  overflow-x: hidden;
  background:
    radial-gradient(circle at 50% 0%, rgba(42, 157, 143, 0.16), transparent 55%),
    #f7f3ea;
}

.hero__eyebrow {
  color: #2a9d8f;
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.16em;
}

.hero__title {
  display: block;
  margin-top: 10px;
  color: #0b3c5d;
  font-size: 30px;
  font-weight: 700;
  font-family: "Songti SC", serif;
}

.hero__stats {
  display: flex;
  gap: 10px;
  margin-top: 20px;
}

.nearby {
  margin-top: 16px;
  padding: 14px;
  background: #ffffff;
  border: 1px solid #e5e0d5;
  border-radius: 16px;
}

.nearby__head {
  display: flex;
  align-items: center;
  gap: 10px;
}

.nearby__titles {
  flex: 1;
  min-width: 0;
}

.nearby__title {
  display: block;
  color: #0b3c5d;
  font-size: 15px;
  font-weight: 700;
}

.nearby__sub {
  display: block;
  margin-top: 3px;
  color: #6b7280;
  font-size: 12px;
  line-height: 1.5;
}

.nearby__btn {
  flex-shrink: 0;
  padding: 8px 12px;
  border-radius: 999px;
  background: #1f7a6e;
  color: #ffffff;
  font-size: 12px;
  font-weight: 700;
}

.nearby__list {
  margin-top: 10px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.nearby__item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px;
  border-radius: 12px;
  background: #f7f3ea;
}

.nearby__rank {
  width: 24px;
  height: 24px;
  line-height: 24px;
  text-align: center;
  border-radius: 50%;
  background: #e9c46a;
  color: #20160a;
  font-size: 12px;
  font-weight: 700;
  flex-shrink: 0;
}

.nearby__body {
  flex: 1;
  min-width: 0;
}

.nearby__name {
  display: block;
  color: #0b3c5d;
  font-size: 14px;
  font-weight: 700;
}

.nearby__meta {
  display: block;
  margin-top: 2px;
  color: #6b7280;
  font-size: 11px;
}

.nearby__dist {
  flex-shrink: 0;
  color: #1f7a6e;
  font-size: 13px;
  font-weight: 700;
}

.nearby__error {
  display: block;
  margin-top: 8px;
  color: #c0392b;
  font-size: 12px;
  line-height: 1.5;
}

.nearby__map {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  margin-top: 10px;
  padding: 9px 10px;
  border-radius: 10px;
  background: #eef4f1;
  border: 1px solid #cfe3dc;
}

.nearby__map-text {
  flex: 1;
  min-width: 0;
  color: #0b3c5d;
  font-size: 12px;
  font-weight: 700;
  line-height: 1.5;
}

.nearby__map-go {
  flex-shrink: 0;
  color: #1f7a6e;
  font-size: 16px;
  font-weight: 700;
}

.stat {
  flex: 1;
  min-width: 0;
  padding: 14px 12px;
  background: #ffffff;
  border: 1px solid #e5e0d5;
  border-radius: 14px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.stat__num {
  color: #0b3c5d;
  font-size: 18px;
  font-weight: 700;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.stat__label {
  color: #6b7280;
  font-size: 12px;
}

.tip {
  margin-top: 24px;
  padding: 18px;
  background: #ffffff;
  border: 1px solid #e5e0d5;
  border-radius: 14px;
  color: #4b5563;
  font-size: 14px;
  line-height: 1.7;
}

.tip--error {
  border-color: #f3b5ad;
  background: #fff5f4;
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.tip__retry {
  color: #e76f51;
  font-weight: 700;
}

.routes {
  margin-top: 22px;
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.route {
  padding: 18px;
  background: #ffffff;
  border: 1px solid #e5e0d5;
  border-left-width: 5px;
  border-radius: 16px;
  box-shadow: 0 8px 26px rgba(11, 60, 93, 0.06);
}

.route__head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 10px;
}

.route__titles {
  flex: 1;
  min-width: 0;
}

.route__title {
  display: block;
  color: #0b3c5d;
  font-size: 19px;
  font-weight: 700;
}

.route__subtitle {
  display: block;
  margin-top: 6px;
  color: #6b7280;
  font-size: 13px;
  line-height: 1.6;
}

.route__count {
  color: #2a9d8f;
  font-size: 13px;
  font-weight: 700;
  white-space: nowrap;
}

.route__mission {
  margin-top: 14px;
  padding: 10px 12px;
  background: #f7f3ea;
  border-radius: 10px;
  display: flex;
  gap: 8px;
}

.route__mission-label {
  color: #e76f51;
  font-size: 12px;
  font-weight: 700;
  white-space: nowrap;
}

.route__mission-text {
  color: #4b5563;
  font-size: 13px;
  line-height: 1.6;
}

.spots {
  margin-top: 12px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.spot {
  display: flex;
  gap: 12px;
  align-items: center;
  padding: 10px;
  border-radius: 12px;
  background: #faf8f3;
}

.spot__cover {
  width: 64px;
  height: 64px;
  border-radius: 10px;
  background: #e5e0d5;
  flex-shrink: 0;
}

.spot__body {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.spot__name {
  color: #0b3c5d;
  font-size: 15px;
  font-weight: 700;
}

.spot__meta {
  color: #2a9d8f;
  font-size: 12px;
}

.spot__summary {
  color: #6b7280;
  font-size: 12px;
  line-height: 1.5;
  overflow: hidden;
  text-overflow: ellipsis;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
}

.spot__arrow {
  color: #b8b2a6;
  font-size: 22px;
}

.route__tips {
  display: block;
  margin-top: 12px;
  color: #9ca3af;
  font-size: 12px;
  line-height: 1.6;
}

.quick {
  position: fixed;
  left: 20px;
  right: 20px;
  bottom: 20px;
  display: flex;
  gap: 12px;
}

.quick__item {
  flex: 1;
  padding: 14px;
  background: #0b3c5d;
  border-radius: 14px;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  box-shadow: 0 10px 24px rgba(11, 60, 93, 0.22);
}

.quick__icon {
  font-size: 16px;
}

.quick__text {
  color: #f7f3ea;
  font-size: 14px;
  font-weight: 700;
}

/* 桌面浏览器里页面被收成 430px 居中，底部悬浮条也要跟着对齐，否则会铺到灰底上 */
@media screen and (min-width: 520px) {
  .quick {
    left: 50%;
    right: auto;
    width: 390px;
    margin-left: -195px;
  }
}

.tools {
  display: flex;
  gap: 8px;
  margin: 12px 0 14px;
}

.tool {
  flex: 1;
  min-width: 0;
  padding: 11px 8px;
  border-radius: 14px;
  background: #fff;
  border: 1px solid #ece7db;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 3px;
  text-align: center;
  box-shadow: 0 3px 10px rgba(11, 60, 93, 0.05);
}

.tool__icon {
  font-size: 18px;
  line-height: 1.2;
}

.tool__title {
  color: #0b3c5d;
  font-size: 12px;
  font-weight: 700;
  white-space: nowrap;
}

.tool__sub {
  color: #9ca3af;
  font-size: 10px;
  line-height: 1.4;
  white-space: nowrap;
}

.route__side {
  flex-shrink: 0;
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 4px;
}

.route__map {
  padding: 3px 8px;
  border-radius: 999px;
  background: #eef4f1;
  color: #1f7a6e;
  font-size: 10px;
  font-weight: 700;
  white-space: nowrap;
}
.offline-banner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-top: 12px;
  padding: 9px 12px;
  border-radius: 12px;
  background: #fff7e6;
  border: 1px solid #ecd4a6;
}
.offline-banner__text {
  flex: 1;
  color: #8a5a1f;
  font-size: 11.5px;
  line-height: 1.55;
}
.offline-banner__link {
  flex-shrink: 0;
  color: #0b3c5d;
  font-size: 11.5px;
  font-weight: 700;
}
.hero__actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 13px; }
.hero__action { padding: 7px 12px; border-radius: 999px; background: rgba(255,255,255,.14); color: #f7f3ea; font-size: 12px; font-weight: 700; border: 1px solid rgba(255,255,255,.25); }
.hero__action--gold { background: #f4d48f; color: #3f2a12; border-color: #f4d48f; }
.primary-grid { display: grid; grid-template-columns: 1fr; gap: 9px; margin-top: 12px; }
.primary-card { display: flex; align-items: center; gap: 11px; padding: 13px 14px; border-radius: 15px; background: #fff; border: 1px solid #e9e2d4; box-shadow: 0 4px 12px rgba(11,60,93,.05); }
.primary-card--task { background: linear-gradient(135deg, #0b3c5d, #1f7a6e); color: #f7f3ea; border-color: #1f7a6e; }
.primary-card__icon { font-size: 25px; }
.primary-card__body { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 3px; }
.primary-card__title { font-size: 15px; font-weight: 700; color: #0b3c5d; }
.primary-card--task .primary-card__title { color: #fff8ea; }
.primary-card__sub { font-size: 11px; color: #7b8792; }
.primary-card--task .primary-card__sub { color: #d2e6df; }
.primary-card__go { font-size: 24px; color: #c4b9a6; }
.primary-card--task .primary-card__go { color: #f8dc9d; }
.more-toggle { margin-top: 9px; padding: 9px 10px; text-align: center; border-radius: 11px; background: #fff; border: 1px dashed #dfd5c4; color: #0b3c5d; font-size: 12px; font-weight: 600; }
</style>
