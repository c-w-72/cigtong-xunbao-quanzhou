<!--
  pages/achievements/achievements.vue：泉州研学勋章、足迹成就海报、个人成长报告与公开分享。
  职责：聚合本人真实打卡/收藏/小组任务 + 本地小测成绩 → 计算 9 枚成就徽章；
  Canvas 生成足迹成就海报；调用 /reports/personal 生成个人 AI 成长报告并生成只读分享页。
-->
<template>
  <view class="page">
    <view class="hero">
      <text class="hero__eyebrow">🏅 泉州研学勋章 · 足迹成就</text>
      <text class="hero__title">{{ nickname }}的泉州世遗研学档案</text>
      <text class="hero__sub">把走过的点位、收藏的心愿、小组任务和小测成绩，变成你的勋章墙与可分享的成长海报。</text>
      <view class="hero__progress">
        <text class="hero__progress-num">{{ earnedCount }}<text class="hero__progress-total"> / {{ badges.length }}</text></text>
        <text class="hero__progress-label">枚勋章已解锁</text>
      </view>
    </view>

    <view v-if="state === 'loading'" class="tip">正在整理你的研学档案…</view>
    <view v-else-if="state === 'error'" class="tip tip--error">
      <text>{{ errorText }}</text>
      <view class="retry" @click="load">重新加载</view>
    </view>
    <template v-else>
      <view class="stats">
        <view class="stat"><text class="stat__num">{{ stampCount }}</text><text class="stat__label">盖章点位</text></view>
        <view class="stat"><text class="stat__num">{{ totalCheckins }}</text><text class="stat__label">有效打卡</text></view>
        <view class="stat"><text class="stat__num">{{ favoriteCount }}</text><text class="stat__label">收藏点位</text></view>
        <view class="stat"><text class="stat__num stat__num--sm">{{ quizBestText }}</text><text class="stat__label">小测最佳</text></view>
      </view>

      <view class="actions">
        <view class="act act--gold" @click="makePoster">🖼 生成足迹成就海报</view>
        <view class="act act--green" :class="{ 'act--busy': reportLoading }" @click="createReport">
          {{ reportLoading ? 'AI 正在写报告…' : (report ? '✨ 重新生成成长报告' : '✨ 生成我的成长报告') }}
        </view>
      </view>

      <view class="section">
        <view class="section__head">
          <text class="section__title">勋章墙</text>
          <text class="section__meta">已解锁 {{ earnedCount }}/{{ badges.length }}</text>
        </view>
        <view class="badges">
          <view v-for="badge in badges" :key="badge.key" class="badge" :class="{ 'badge--on': badge.earned }">
            <text class="badge__icon">{{ badge.icon }}</text>
            <text class="badge__name">{{ badge.title }}</text>
            <text class="badge__desc">{{ badge.desc }}</text>
            <text class="badge__progress">{{ badge.earned ? '已解锁' : badge.progress }}</text>
          </view>
        </view>
      </view>

      <view class="section">
        <view class="section__head">
          <text class="section__title">盖章足迹</text>
          <text class="section__meta">{{ stampCount }} 站 · {{ districtCount }} 个区县</text>
        </view>
        <view v-if="!stampedSpots.length" class="empty">还没有盖章足迹。到点位 500 米内打开盖章页，点亮第一站吧。</view>
        <view v-else class="footprints">
          <view v-for="spot in stampedSpots" :key="spot.spot_id" class="foot" @click="openSpot(spot.spot_id)">
            <text class="foot__dot">✓</text>
            <view class="foot__body">
              <text class="foot__name">{{ spot.spot_name }}</text>
              <text class="foot__meta">{{ spot.district }} · 最近 {{ (spot.last_time || '').slice(0, 16) }}</text>
            </view>
          </view>
        </view>
      </view>

      <view v-if="report" class="report">
        <view class="report__head">
          <text class="report__title">{{ report.title }}</text>
          <text class="report__tag">{{ report.generated_by === 'ai' ? 'AI 生成' : '规则模板' }}</text>
        </view>
        <text class="report__summary">{{ report.summary }}</text>
        <view class="report__cols">
          <view class="report__col">
            <text class="report__col-title">本次亮点</text>
            <text v-for="item in report.highlights" :key="item" class="report__item">• {{ item }}</text>
          </view>
          <view class="report__col">
            <text class="report__col-title">下一步建议</text>
            <text v-for="(item, index) in report.suggestions" :key="item" class="report__item">{{ index + 1 }}. {{ item }}</text>
          </view>
        </view>
        <text v-if="report.notice" class="report__notice">{{ report.notice }}</text>
        <view class="report__actions">
          <select v-if="report" v-model="shareExpiresDays" class="share-expiry-select">
            <option :value="7">7 天有效</option>
            <option :value="30">30 天有效</option>
            <option :value="90">90 天有效</option>
            <option :value="0">永久有效</option>
          </select>
          <view class="act act--green" :class="{ 'act--busy': shareLoading }" @click="createShare">
            {{ shareLoading ? '正在生成分享页…' : (shareInfo ? '🔗 刷新公开分享页' : '🔗 生成公开分享页') }}
          </view>
        </view>
        <view class="report-feedback">
          <text>这份报告对你有帮助吗？</text>
          <text class="report-feedback__btn" @click="sendFeedback(true)">👍 有用</text>
          <text class="report-feedback__btn" @click="sendFeedback(false)">✍ 需改进</text>
          <text v-if="feedbackMessage" class="report-feedback__msg">{{ feedbackMessage }}</text>
        </view>
        <view v-if="shareInfo" class="share-box">
          <text class="share-box__title">只读分享链接（可发给老师/家长）</text>
          <text class="share-box__url" selectable>{{ shareInfo.url }}</text>
          <text class="share-box__meta">
            {{ shareInfo.revoked ? '已撤回（旧链接永久失效）' : (shareInfo.expires_at ? `有效期至 ${String(shareInfo.expires_at).slice(0, 16)}` : '永久有效') }}
            · 已访问 {{ shareInfo.view_count || 0 }} 次{{ shareInfo.last_view_time ? ` · 最近 ${String(shareInfo.last_view_time).slice(5, 16)}` : '' }}
          </text>
          <view class="share-box__actions">
            <view v-if="!shareInfo.revoked" class="mini-btn" @click="copyShare">复制链接</view>
            <view v-if="!shareInfo.revoked" class="mini-btn" @click="openSharePage">打开 / 打印</view>
            <view v-if="!shareInfo.revoked" class="mini-btn" @click="refreshShareInfo">刷新访问</view>
            <view v-if="!shareInfo.revoked" class="mini-btn mini-btn--danger" @click="revokeShare">撤回链接</view>
            <view v-if="shareInfo.revoked" class="mini-btn" @click="createShare">重新生成链接</view>
          </view>
        </view>
      </view>
    </template>

    <view v-if="posterUrl" class="poster-modal" @click="closePoster">
      <view class="poster-card" @click.stop>
        <scroll-view scroll-y class="poster-scroll">
          <image class="poster-img" :src="posterUrl" mode="widthFix" show-menu-by-longpress />
        </scroll-view>
        <text class="poster-hint">手机上长按图片可保存；电脑上点「保存 PNG」下载</text>
        <view class="poster-actions">
          <a v-if="canDownload" class="poster-btn poster-btn--primary" :href="posterUrl" :download="posterFileName">保存 PNG</a>
          <view v-else class="poster-btn poster-btn--primary" @click="savePosterHint">保存 PNG</view>
          <view class="poster-btn" @click="closePoster">关闭</view>
        </view>
      </view>
    </view>
  </view>
</template>

<script setup>
import { computed, ref } from 'vue'
import { onShow, onUnload } from '@dcloudio/uni-app'
import {
  fetchFavorites,
  fetchMe,
  fetchMyCheckins,
  fetchMyQuizAttempts,
  fetchMyTasks,
  fetchPersonalShareInfo,
  feedbackPersonalReport,
  generatePersonalReport,
  revokePersonalShare,
  sharePersonalReport
} from '../../api/index.js'
import { readQuizStats } from '../../utils/quizStats.js'

const state = ref('loading')
const errorText = ref('')
const nickname = ref('研学同学')
const checkins = ref([])
const totalCheckins = ref(0)
const favorites = ref([])
const tasks = ref([])
const quiz = ref(readQuizStats())
const report = ref(null)
const reportLoading = ref(false)
const shareInfo = ref(null)
const shareLoading = ref(false)
const shareExpiresDays = ref(30)
const feedbackMessage = ref('')
const quizSource = ref('local')
const posterUrl = ref('')
const posterFileName = ref('刺桐寻宝-泉州研学足迹成就海报.png')
const canDownload = ref(false)
let reqSeq = 0

const stampedSpots = computed(() => {
  const map = new Map()
  for (const item of checkins.value) {
    const existing = map.get(item.spot_id)
    if (!existing || item.checkin_time > existing.last_time) {
      map.set(item.spot_id, {
        spot_id: item.spot_id,
        spot_name: item.spot_name,
        district: item.district || '',
        last_time: item.checkin_time || ''
      })
    }
  }
  return Array.from(map.values()).sort((a, b) => String(b.last_time).localeCompare(String(a.last_time)))
})
const stampCount = computed(() => stampedSpots.value.length)
const favoriteCount = computed(() => favorites.value.length)
const districtCount = computed(() => new Set(stampedSpots.value.map((spot) => spot.district).filter(Boolean)).size)
const quizBestText = computed(() => (quiz.value.attempts > 0 ? `${quiz.value.bestCorrect}/${quiz.value.bestTotal}` : '未挑战'))
const earnedCount = computed(() => badges.value.filter((item) => item.earned).length)

const badges = computed(() => {
  const stamps = stampCount.value
  const favs = favoriteCount.value
  const q = quiz.value
  const perfect = q.attempts > 0 && q.bestCorrect >= q.bestTotal && q.bestCorrect >= 1
  const joined = tasks.value.length
  const completed = tasks.value.filter((item) => item.progress_percent >= 100).length
  return [
    { key: 'first', icon: '🌱', title: '初来乍到', desc: '点亮第 1 个盖章点位', earned: stamps >= 1, progress: `${Math.min(stamps, 1)}/1` },
    { key: 'three', icon: '👣', title: '泉州小行者', desc: '累计点亮 3 个点位', earned: stamps >= 3, progress: `${Math.min(stamps, 3)}/3` },
    { key: 'eight', icon: '🧭', title: '世遗探索家', desc: '累计点亮 8 个点位', earned: stamps >= 8, progress: `${Math.min(stamps, 8)}/8` },
    { key: 'all', icon: '🏆', title: '泉州世遗通关王', desc: '点亮全部 16 个上架点位', earned: stamps >= 16, progress: `${Math.min(stamps, 16)}/16` },
    { key: 'fav', icon: '⭐', title: '心动收藏家', desc: '收藏 3 个喜欢的点位', earned: favs >= 3, progress: `${Math.min(favs, 3)}/3` },
    { key: 'quiz', icon: '🎓', title: '小测满分王', desc: '研学小测获得一次满分', earned: perfect, progress: perfect ? '已达成' : quizBestText.value },
    { key: 'districts', icon: '🗺️', title: '跨区研学达人', desc: '在 3 个区县留下足迹', earned: districtCount.value >= 3, progress: `${Math.min(districtCount.value, 3)}/3` },
    { key: 'team', icon: '🤝', title: '小组同行者', desc: '加入 1 个小组研学任务', earned: joined >= 1, progress: `${Math.min(joined, 1)}/1` },
    { key: 'teamdone', icon: '🎉', title: '团队点亮者', desc: '所在小组任务完成 100%', earned: completed >= 1, progress: `${completed}/1` }
  ]
})

async function load() {
  const seq = ++reqSeq
  state.value = 'loading'
  errorText.value = ''
  try {
    const [mine, favs, me, myTasks] = await Promise.all([
      fetchMyCheckins({ page: 1, page_size: 100 }, { showError: false }),
      fetchFavorites({ showError: false }),
      fetchMe({ showError: false }),
      fetchMyTasks({ showError: false })
    ])
    if (seq !== reqSeq) return
    checkins.value = mine.list || []
    totalCheckins.value = mine.total || checkins.value.length
    favorites.value = favs.list || []
    tasks.value = myTasks.list || []
    nickname.value = me.nickname || '研学同学'
    const localQuiz = readQuizStats()
    try {
      const cloudQuiz = await fetchMyQuizAttempts({ showError: false })
      if (cloudQuiz.stats && cloudQuiz.stats.attempts > 0) {
        quiz.value = {
          attempts: cloudQuiz.stats.attempts,
          bestCorrect: cloudQuiz.stats.best_correct,
          bestTotal: cloudQuiz.stats.best_total || 3,
          totalCorrect: cloudQuiz.stats.total_correct,
          spots: cloudQuiz.stats.spots
        }
        quizSource.value = 'cloud'
      } else {
        quiz.value = localQuiz
        quizSource.value = 'local'
      }
    } catch {
      quiz.value = localQuiz
      quizSource.value = 'local'
    }
    if (seq === reqSeq) loadShareInfo()
    state.value = 'ok'
  } catch (error) {
    if (seq !== reqSeq) return
    state.value = 'error'
    errorText.value = error?.message || '档案加载失败，请稍后重试'
  }
}

async function loadShareInfo() {
  try {
    const info = await fetchPersonalShareInfo({ showError: false })
    if (info.exists) {
      shareInfo.value = { ...info, url: info.url || shareInfo.value?.url }
    }
  } catch {
    // 分享状态刷新失败不影响成长档案
  }
}

function quizPayload() {
  return {
    attempts: Number(quiz.value.attempts) || 0,
    bestCorrect: Number(quiz.value.bestCorrect) || 0,
    bestTotal: Number(quiz.value.bestTotal) || 3,
    totalCorrect: Number(quiz.value.totalCorrect) || 0
  }
}

async function createReport() {
  if (reportLoading.value) return
  reportLoading.value = true
  try {
    quiz.value = readQuizStats()
    report.value = await generatePersonalReport(quizPayload(), { showError: true })
    shareInfo.value = null
    uni.showToast({
      title: report.value.generated_by === 'ai' ? 'AI 成长报告已生成' : '成长报告已生成（规则模板）',
      icon: 'none'
    })
  } catch (error) {
    uni.showToast({ title: String(error?.message || '报告生成失败，请稍后再试').slice(0, 40), icon: 'none' })
  } finally {
    reportLoading.value = false
  }
}

async function createShare() {
  if (!report.value || shareLoading.value) return
  shareLoading.value = true
  try {
    const shared = await sharePersonalReport(
      { quiz: quizPayload(), report: report.value, expires_days: shareExpiresDays.value },
      { showError: true }
    )
    if (shared.report) report.value = shared.report
    shareInfo.value = { ...shared, exists: true }
    feedbackMessage.value = ''
    uni.showToast({ title: shared.refreshed ? '分享页已刷新，原链接仍有效' : '公开分享页已生成', icon: 'none' })
  } catch (error) {
    uni.showToast({ title: String(error?.message || '分享页生成失败').slice(0, 40), icon: 'none' })
  } finally {
    shareLoading.value = false
  }
}

async function refreshShareInfo() {
  await loadShareInfo()
}

async function revokeShare() {
  uni.showModal({
    title: '撤回公开分享页',
    content: '撤回后原链接永久失效，家长/老师将无法打开；可重新生成新链接。',
    confirmText: '撤回',
    success: async (res) => {
      if (!res.confirm) return
      try {
        const info = await revokePersonalShare({ showError: true })
        shareInfo.value = { ...shareInfo.value, ...info, exists: true }
        uni.showToast({ title: '分享链接已撤回', icon: 'none' })
      } catch {
        // 拦截器已提示
      }
    }
  })
}

function openSharePage() {
  if (shareInfo.value?.url && typeof window !== 'undefined') window.open(shareInfo.value.url, '_blank', 'noopener')
}

async function sendFeedback(helpful) {
  if (!report.value) return
  try {
    const data = await feedbackPersonalReport(helpful, '', { showError: true })
    feedbackMessage.value = helpful ? `感谢反馈！已记录（累计 ${data.summary.total} 条）` : '已记录改进建议，可重新生成报告再分享'
  } catch {
    // 拦截器已提示
  }
}

async function copyShare() {
  if (!shareInfo.value) return
  let copied = false
  try {
    if (typeof navigator !== 'undefined' && navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(shareInfo.value.url)
      copied = true
    }
  } catch {
    copied = false
  }
  if (copied) uni.showToast({ title: '分享链接已复制', icon: 'none' })
  else uni.showToast({ title: '请长按上方链接复制', icon: 'none' })
}

function openShare() {
  if (!shareInfo.value) return
  if (typeof window !== 'undefined' && window.open) window.open(shareInfo.value.url, '_blank', 'noopener')
  else copyShare()
}

function openSpot(id) {
  uni.navigateTo({ url: `/pages/spots/detail?id=${id}` })
}

function roundRect(ctx, x, y, w, h, r) {
  ctx.beginPath()
  ctx.moveTo(x + r, y)
  ctx.arcTo(x + w, y, x + w, y + h, r)
  ctx.arcTo(x + w, y + h, x, y + h, r)
  ctx.arcTo(x, y + h, x, y, r)
  ctx.arcTo(x, y, x + w, y, r)
  ctx.closePath()
}

function fitText(ctx, text, maxWidth) {
  const value = String(text || '')
  if (ctx.measureText(value).width <= maxWidth) return value
  let result = value
  while (result.length > 1 && ctx.measureText(`${result}…`).width > maxWidth) result = result.slice(0, -1)
  return `${result}…`
}

function drawPoster() {
  if (typeof document === 'undefined') return ''
  const canvas = document.createElement('canvas')
  const W = 750
  const H = 1240
  canvas.width = W
  canvas.height = H
  const ctx = canvas.getContext('2d')
  if (!ctx) return ''
  const bodyFont = '"PingFang SC","Microsoft YaHei","Noto Sans CJK SC",sans-serif'
  const bg = ctx.createLinearGradient(0, 0, W, H)
  bg.addColorStop(0, '#f9f0df')
  bg.addColorStop(0.52, '#f1f5ec')
  bg.addColorStop(1, '#e4eff0')
  ctx.fillStyle = bg
  ctx.fillRect(0, 0, W, H)
  ctx.fillStyle = 'rgba(201,149,82,.12)'
  ctx.beginPath()
  ctx.arc(680, 1040, 150, 0, Math.PI * 2)
  ctx.fill()
  ctx.beginPath()
  ctx.arc(42, 430, 96, 0, Math.PI * 2)
  ctx.fill()

  const head = ctx.createLinearGradient(38, 34, 712, 258)
  head.addColorStop(0, '#0b3c5d')
  head.addColorStop(0.6, '#1f6b68')
  head.addColorStop(1, '#a66a2c')
  roundRect(ctx, 38, 34, W - 76, 224, 30)
  ctx.fillStyle = head
  ctx.fill()
  ctx.fillStyle = '#f3d9a4'
  ctx.font = `700 20px ${bodyFont}`
  ctx.fillText('刺桐寻宝 · 泉州世遗研学', 74, 94)
  ctx.fillStyle = '#fff9ec'
  ctx.font = `700 46px ${bodyFont}`
  ctx.fillText(fitText(ctx, `${nickname.value}的研学足迹`, 530), 72, 160)
  ctx.font = `500 23px ${bodyFont}`
  ctx.fillStyle = '#d7ede6'
  ctx.fillText('泉州研学勋章 · 足迹成就海报', 74, 204)
  ctx.fillStyle = '#cfe3dc'
  ctx.font = `400 19px ${bodyFont}`
  ctx.fillText(`生成于 ${new Date().toLocaleDateString('zh-CN')} · 已解锁 ${earnedCount.value}/${badges.value.length} 枚勋章`, 74, 238)
  ctx.save()
  ctx.globalAlpha = 0.9
  ctx.strokeStyle = '#e8c078'
  ctx.lineWidth = 4
  ctx.beginPath()
  ctx.arc(648, 130, 51, 0, Math.PI * 2)
  ctx.stroke()
  ctx.fillStyle = '#f7e3b6'
  ctx.font = '700 50px "Songti SC","SimSun",serif'
  ctx.textAlign = 'center'
  ctx.textBaseline = 'middle'
  ctx.fillText('泉', 648, 133)
  ctx.restore()

  const stats = [
    ['盖章点位', `${stampCount.value} 站`],
    ['有效打卡', `${totalCheckins.value} 次`],
    ['收藏点位', `${favoriteCount.value} 个`],
    ['小测最佳', quizBestText.value]
  ]
  stats.forEach((pair, index) => {
    const x = 38 + index * 173
    roundRect(ctx, x, 280, 156, 108, 20)
    ctx.fillStyle = 'rgba(255,253,248,.96)'
    ctx.fill()
    ctx.strokeStyle = 'rgba(207,183,140,.55)'
    ctx.lineWidth = 2
    ctx.stroke()
    ctx.textAlign = 'center'
    ctx.textBaseline = 'alphabetic'
    ctx.fillStyle = '#7c6a59'
    ctx.font = `500 19px ${bodyFont}`
    ctx.fillText(pair[0], x + 78, 320)
    ctx.fillStyle = '#0b3c5d'
    ctx.font = `700 31px ${bodyFont}`
    ctx.fillText(fitText(ctx, pair[1], 136), x + 78, 362)
  })
  ctx.textAlign = 'left'
  ctx.textBaseline = 'alphabetic'
  ctx.fillStyle = '#8a3720'
  ctx.font = `700 27px ${bodyFont}`
  ctx.fillText('研学勋章墙', 42, 438)
  ctx.fillStyle = '#8c7a69'
  ctx.font = `500 19px ${bodyFont}`
  ctx.textAlign = 'right'
  ctx.fillText(`已解锁 ${earnedCount.value}/${badges.value.length}`, 708, 438)
  ctx.textAlign = 'left'

  badges.value.forEach((badge, index) => {
    const x = 42 + (index % 3) * 226
    const y = 456 + Math.floor(index / 3) * 134
    roundRect(ctx, x, y, 212, 120, 20)
    ctx.fillStyle = badge.earned ? '#fff8e8' : 'rgba(255,253,248,.68)'
    ctx.fill()
    ctx.strokeStyle = badge.earned ? '#d5ad66' : '#ddd5c8'
    ctx.lineWidth = 2.5
    ctx.stroke()
    ctx.save()
    ctx.globalAlpha = badge.earned ? 1 : 0.35
    ctx.font = '34px "Segoe UI Emoji","Apple Color Emoji","Noto Color Emoji",sans-serif'
    ctx.fillText(badge.icon, x + 16, y + 48)
    ctx.restore()
    ctx.fillStyle = badge.earned ? '#5b351d' : '#9b9389'
    ctx.font = `700 20px ${bodyFont}`
    ctx.fillText(fitText(ctx, badge.title, 136), x + 60, y + 42)
    ctx.fillStyle = badge.earned ? '#7f6a52' : '#aaa298'
    ctx.font = `400 16px ${bodyFont}`
    ctx.fillText(fitText(ctx, badge.desc, 180), x + 18, y + 78)
    ctx.fillStyle = badge.earned ? '#a86b1f' : '#aaa298'
    ctx.font = `700 16px ${bodyFont}`
    ctx.textAlign = 'right'
    ctx.fillText(badge.earned ? '✦ 已解锁' : fitText(ctx, badge.progress, 150), x + 194, y + 103)
    ctx.textAlign = 'left'
  })

  const footTop = 456 + 3 * 134 + 16
  ctx.fillStyle = '#8a3720'
  ctx.font = `700 27px ${bodyFont}`
  ctx.fillText('我的盖章足迹', 42, footTop + 34)
  ctx.fillStyle = '#8c7a69'
  ctx.font = `500 18px ${bodyFont}`
  ctx.textAlign = 'right'
  ctx.fillText(`${stampCount.value} 个点位 · ${districtCount.value} 个区县`, 708, footTop + 34)
  ctx.textAlign = 'left'
  ctx.font = `500 19px ${bodyFont}`
  let chipX = 42
  let chipY = footTop + 52
  const chipH = 38
  const names = stampedSpots.value.map((item) => item.spot_name)
  if (!names.length) {
    ctx.fillStyle = '#8c7a69'
    ctx.fillText('还没有盖章足迹，下一站等你点亮。', 42, chipY + 28)
  } else {
    names.slice(0, 15).forEach((name) => {
      const width = Math.min(214, ctx.measureText(name).width + 48)
      if (chipX + width > W - 40) {
        chipX = 42
        chipY += chipH + 10
      }
      roundRect(ctx, chipX, chipY, width, chipH, 19)
      ctx.fillStyle = '#fffaf0'
      ctx.fill()
      ctx.strokeStyle = '#dcc293'
      ctx.lineWidth = 1.5
      ctx.stroke()
      ctx.fillStyle = '#1f7a6e'
      ctx.fillText('✓', chipX + 12, chipY + 26)
      ctx.fillStyle = '#4a3a29'
      ctx.fillText(fitText(ctx, name, width - 48), chipX + 34, chipY + 26)
      chipX += width + 10
    })
  }
  ctx.strokeStyle = 'rgba(168,125,78,.35)'
  ctx.lineWidth = 1.5
  ctx.beginPath()
  ctx.moveTo(42, 1168)
  ctx.lineTo(W - 42, 1168)
  ctx.stroke()
  ctx.textAlign = 'center'
  ctx.fillStyle = '#8c7a69'
  ctx.font = `400 18px ${bodyFont}`
  ctx.fillText('带着好奇出发，把泉州世遗走成自己的成长故事', W / 2, 1204)
  return canvas.toDataURL('image/png')
}

function makePoster() {
  try {
    const url = drawPoster()
    if (!url) {
      uni.showToast({ title: '当前浏览器不支持 Canvas 海报', icon: 'none' })
      return
    }
    posterUrl.value = url
    posterFileName.value = `刺桐寻宝-${nickname.value}-研学足迹海报.png`
    canDownload.value = typeof document !== 'undefined'
  } catch (error) {
    uni.showToast({ title: '海报生成失败，请重试', icon: 'none' })
  }
}

function savePosterHint() {
  uni.showToast({ title: '请长按海报图片保存', icon: 'none' })
}

function closePoster() {
  posterUrl.value = ''
}

onShow(() => {
  load()
})

onUnload(() => {
  reqSeq += 1
})
</script>

<style scoped>
.page { min-height: 100vh; padding: 18px 16px 40px; box-sizing: border-box; background: #f7f3ea; }
.hero { padding: 20px 18px; border-radius: 18px; background: linear-gradient(135deg, #0b3c5d, #1f7a6e 62%, #a66a2c); color: #f7f3ea; position: relative; overflow: hidden; }
.hero__eyebrow { display: block; font-size: 12px; color: #f2d191; font-weight: 700; letter-spacing: 0.06em; }
.hero__title { display: block; margin-top: 8px; font-size: 23px; line-height: 1.4; font-weight: 700; font-family: "Songti SC", serif; }
.hero__sub { display: block; margin-top: 8px; color: #d5e8e1; font-size: 12px; line-height: 1.7; max-width: 88%; }
.hero__progress { margin-top: 12px; display: inline-flex; align-items: baseline; gap: 6px; padding: 6px 12px; border-radius: 999px; background: rgba(255, 255, 255, 0.14); }
.hero__progress-num { font-size: 25px; font-weight: 700; color: #f8dc9d; }
.hero__progress-total { font-size: 14px; color: #e6dfcc; }
.hero__progress-label { font-size: 11px; color: #d5e8e1; }
.tip { margin-top: 18px; padding: 28px 16px; text-align: center; background: #fff; border-radius: 14px; color: #8b97a3; font-size: 13px; }
.tip--error { color: #b45309; }
.retry { display: inline-block; margin-top: 10px; padding: 7px 16px; border-radius: 999px; background: #0b3c5d; color: #f7f3ea; font-size: 12px; }
.stats { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; margin-top: 12px; }
.stat { background: #fff; border-radius: 12px; padding: 11px 4px 9px; text-align: center; border: 1px solid #ece5d8; }
.stat__num { display: block; color: #0b3c5d; font-size: 21px; font-weight: 700; line-height: 1.25; }
.stat__num--sm { font-size: 17px; line-height: 1.55; }
.stat__label { display: block; margin-top: 2px; color: #8b97a3; font-size: 11px; }
.actions { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 12px; }
.act { flex: 1; min-width: 140px; padding: 12px 10px; border-radius: 13px; text-align: center; font-size: 13px; font-weight: 700; line-height: 1.5; }
.act--gold { background: linear-gradient(135deg, #b47c2d, #d8a750); color: #fffaf0; }
.act--green { background: #0b3c5d; color: #f7f3ea; }
.act--busy { opacity: 0.65; }
.section { margin-top: 16px; background: #fff; border-radius: 16px; padding: 15px 14px 12px; }
.section__head { display: flex; justify-content: space-between; align-items: baseline; margin-bottom: 10px; }
.section__title { color: #0b3c5d; font-size: 16px; font-weight: 700; }
.section__meta { color: #9ca3af; font-size: 11px; }
.badges { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 9px; }
.badge { border-radius: 13px; padding: 10px 8px 9px; background: #f7f6f2; border: 1px solid #ece8df; opacity: 0.7; text-align: center; }
.badge--on { opacity: 1; background: linear-gradient(155deg, #fff8e9, #fdf4e0); border-color: #dfbd7d; box-shadow: 0 4px 12px rgba(170, 120, 42, 0.12); }
.badge__icon { display: block; font-size: 26px; line-height: 1.25; }
.badge__name { display: block; margin-top: 3px; color: #5b351d; font-size: 12px; font-weight: 700; line-height: 1.4; }
.badge__desc { display: block; margin-top: 3px; color: #8d8377; font-size: 10px; line-height: 1.45; min-height: 29px; }
.badge__progress { display: inline-block; margin-top: 5px; padding: 2px 8px; border-radius: 999px; background: #f2eadc; color: #9a6b2d; font-size: 10px; font-weight: 700; }
.badge--on .badge__progress { background: #1f7a6e; color: #fff; }
.empty { color: #9ca3af; font-size: 12px; line-height: 1.7; padding: 8px 0 4px; }
.footprints { display: flex; flex-direction: column; }
.foot { display: flex; align-items: center; gap: 10px; padding: 8px 0; border-bottom: 1px dashed #eee7db; }
.foot:last-child { border-bottom: 0; }
.foot__dot { width: 24px; height: 24px; line-height: 24px; text-align: center; border-radius: 50%; background: #e7f4ed; color: #1f7a6e; font-size: 12px; font-weight: 700; }
.foot__body { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
.foot__name { color: #1f2937; font-size: 13px; font-weight: 700; }
.foot__meta { color: #9ca3af; font-size: 11px; }
.report { margin-top: 16px; padding: 15px 14px; border-radius: 16px; background: linear-gradient(155deg, #fffdf8, #f7fbf7); border: 1px solid #e8dcc5; }
.report__head { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; }
.report__title { color: #0b3c5d; font-size: 16px; font-weight: 700; line-height: 1.5; }
.report__tag { padding: 2px 8px; border-radius: 999px; background: #1f7a6e; color: #fff; font-size: 10px; }
.report__summary { display: block; margin-top: 8px; color: #3f4b4e; font-size: 13px; line-height: 1.8; }
.report__cols { margin-top: 8px; display: flex; flex-direction: column; gap: 8px; }
.report__col-title { display: block; color: #8a5a2a; font-size: 12px; font-weight: 700; margin-bottom: 3px; }
.report__item { display: block; color: #4b5563; font-size: 12px; line-height: 1.75; }
.report__notice { display: block; margin-top: 7px; color: #a16207; font-size: 11px; }
.report__actions { display: flex; margin-top: 10px; }
.report__actions .act { min-width: 0; }
.share-box { margin-top: 10px; padding: 10px; border-radius: 11px; background: #f5f8f4; border: 1px dashed #c6d8c9; }
.share-box__title { display: block; color: #557064; font-size: 11px; font-weight: 700; }
.share-box__url { display: block; margin-top: 5px; color: #0b3c5d; font-size: 11px; line-height: 1.6; word-break: break-all; font-family: Consolas, monospace; }
.share-box__actions { display: flex; gap: 8px; margin-top: 8px; }
.mini-btn { padding: 6px 12px; border-radius: 999px; background: #fff; border: 1px solid #c6d8c9; color: #1f6b58; font-size: 11px; font-weight: 700; }
.poster-modal { position: fixed; inset: 0; z-index: 99; background: rgba(15, 23, 42, 0.7); display: flex; align-items: center; justify-content: center; padding: 16px; box-sizing: border-box; }
.poster-card { width: 100%; max-width: 460px; background: #fffaf0; border-radius: 18px; padding: 12px; box-sizing: border-box; }
.poster-scroll { max-height: 74vh; border-radius: 12px; overflow: hidden; }
.poster-img { display: block; width: 100%; }
.poster-hint { display: block; text-align: center; color: #8b7862; font-size: 11px; margin: 9px 0; }
.poster-actions { display: flex; gap: 10px; }
.poster-btn { flex: 1; padding: 10px 8px; border-radius: 11px; text-align: center; background: #f0e8d8; color: #5d452a; font-size: 13px; font-weight: 700; text-decoration: none; }
.poster-btn--primary { background: #0b3c5d; color: #fff8ea; }
.share-expiry-select { flex: 0 0 96px; height: 38px; padding: 0 6px; border-radius: 9px; border: 1px solid #d9ceb9; background: #fff; color: #0b3c5d; font-size: 11px; }
.report-feedback { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 10px; margin-top: 10px; color: #7b8790; font-size: 11.5px; }
.report-feedback__btn { padding: 3px 9px; border-radius: 999px; background: #f5f0e5; color: #5c4a2d; font-size: 11.5px; font-weight: 700; }
.report-feedback__msg { flex-basis: 100%; color: #1f7a6e; }
.share-box__meta { display: block; margin-top: 4px; color: #7b8790; font-size: 10.5px; line-height: 1.5; }
.mini-btn--danger { color: #b45309; border-color: #ecd0b0; }
</style>
