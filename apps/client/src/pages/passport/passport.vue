<!--
  pages/passport/passport.vue：研学护照。

  职责：改昵称；展示印章墙（已盖章点位）、收藏列表；点印章跳点位详情。
  依赖：api/index.js 的 fetchMe/updateMe/fetchMyCheckins/fetchFavorites。
-->
<template>
  <view class="page">
    <view v-if="state === 'loading'" class="tip">加载中…</view>
    <view v-else-if="state === 'error'" class="tip tip--error">
      <text>{{ errorText }}</text>
      <text class="tip__retry" @click="load">重试</text>
    </view>
    <template v-else>
    <view class="profile">
      <view class="profile__avatar">{{ (me.nickname || '研').slice(0, 1) }}</view>
      <view class="profile__info">
        <text class="profile__name">{{ me.nickname || '研学同学' }}</text>
        <text class="profile__meta">设备号 {{ me.device_id || '—' }} · 加入于 {{ (me.create_time || '').slice(0, 10) }}</text>
      </view>
      <text class="profile__edit" @click="rename">改昵称</text>
    </view>

    <view class="stats">
      <view class="stat">
        <text class="stat__num">{{ stampedCount }}</text>
        <text class="stat__label">已盖章</text>
      </view>
      <view class="stat">
        <text class="stat__num">{{ favorites.length }}</text>
        <text class="stat__label">已收藏</text>
      </view>
      <view class="stat">
        <text class="stat__num">{{ progress }}%</text>
        <text class="stat__label">通关进度</text>
      </view>
    </view>

    <view class="section">
      <text class="section__title">印章墙</text>
      <view v-if="!checkins.length" class="empty">还没有印章。去点位现场，500 米内就能盖一枚。</view>
      <view v-else class="stamps">
        <view
          v-for="item in checkins"
          :key="item.id"
          class="stamp"
          @click="openSpot(item.spot_id)"
        >
          <text class="stamp__seal">泉</text>
          <text class="stamp__name">{{ item.spot_name }}</text>
          <text class="stamp__time">{{ (item.checkin_time || '').slice(5, 16) }}</text>
        </view>
      </view>
    </view>

    <view class="section">
      <text class="section__title">心愿收藏</text>
      <view v-if="!favorites.length" class="empty">还没有收藏，点位详情里点「收藏」即可加入。</view>
      <view v-for="item in favorites" :key="item.spot_id" class="fav" @click="openSpot(item.spot_id)">
        <image class="fav__cover" :src="item.image" mode="aspectFill" />
        <view class="fav__body">
          <text class="fav__name">{{ item.name }}</text>
          <text class="fav__meta">{{ item.district }} · {{ item.category }}</text>
        </view>
        <text class="fav__arrow">›</text>
      </view>
    </view>

    <view class="cert-card">
      <view class="cert-card__body">
        <text class="cert-card__title">🎓 研学通关证书</text>
        <text class="cert-card__sub">把昵称、已盖章点位、通关进度和小测成绩做成一张可保存的成绩长图。</text>
        <text class="cert-card__quiz">{{ quizText }}</text>
      </view>
      <view class="cert-card__btn" @click="openCertificate">生成证书</view>
    </view>

    <view class="cert-card" style="margin-top: 12px">
      <view class="cert-card__body">
        <text class="cert-card__title">🏅 研学勋章 · 成长报告</text>
        <text class="cert-card__sub">解锁泉州研学勋章墙，生成足迹成就海报、AI 个人成长报告与公开分享页。</text>
      </view>
      <view class="cert-card__btn" @click="openAchievements">去看看</view>
    </view>

    <view class="footer">
      <text class="footer__text">带着护照走完三条路线，就是一份属于你的泉州世遗研学记录。</text>
    </view>
    </template>

    <view v-if="certVisible" class="cert-modal" @click="closeCertificate">
      <view class="cert-modal__card" @click.stop>
        <view class="cert-modal__scroll">
          <image class="cert-modal__img" :src="certDataUrl" mode="widthFix" show-menu-by-longpress />
        </view>
        <text class="cert-modal__hint">手机上长按图片可保存；电脑上点「保存图片」下载 PNG</text>
        <view class="cert-modal__actions">
          <a class="cert-modal__btn cert-modal__btn--primary" :href="certDataUrl" :download="certFileName">保存图片</a>
          <view class="cert-modal__btn" @click="closeCertificate">关闭</view>
        </view>
      </view>
    </view>
  </view>
</template>

<script setup>
import { computed, reactive, ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import { fetchFavorites, fetchMe, fetchMyCheckins, fetchSpots, updateMe } from '../../api/index.js'
import { quizSummaryText, readQuizStats } from '../../utils/quizStats.js'

const me = reactive({ nickname: '', device_id: '', create_time: '' })
const checkins = ref([])
const favorites = ref([])
const totalSpots = ref(0)
const state = ref('loading')
const errorText = ref('')
const quizStats = ref(readQuizStats())
const certVisible = ref(false)
const certDataUrl = ref('')
const certFileName = ref('刺桐寻宝-研学通关证书.png')

const quizText = computed(() => quizSummaryText(quizStats.value))

// 印章墙按「去重点位」展示：同一点位盖多次只放一枚印章
const stampNames = computed(() => {
  const seen = new Set()
  const names = []
  checkins.value.forEach((item) => {
    if (!seen.has(item.spot_id)) {
      seen.add(item.spot_id)
      names.push(item.spot_name || '研学点')
    }
  })
  return names
})

// 通关按「去重点位」算：同一点位重复盖章不重复计入进度
const stampedCount = computed(() => new Set(checkins.value.map((item) => item.spot_id)).size)
// 目标点位数取自接口（当前上架点位数），不再写死 10，后台新增点位后自动同步
const progress = computed(() => {
  if (!totalSpots.value) return 0
  return Math.min(100, Math.round((stampedCount.value / totalSpots.value) * 100))
})

async function load() {
  state.value = 'loading'
  errorText.value = ''
  try {
    const [profile, mine, favs, spots] = await Promise.all([
      fetchMe({ showError: false }),
      fetchMyCheckins({ page_size: 50 }, { showError: false }),
      fetchFavorites({ showError: false }),
      fetchSpots({ page_size: 1 }, { showError: false })
    ])
    Object.assign(me, profile)
    checkins.value = mine.list
    favorites.value = favs.list
    totalSpots.value = spots.total || 0
    quizStats.value = readQuizStats()
    state.value = 'ready'
  } catch (error) {
    // 失败用页内错误态 + 重试，不弹重复 toast
    state.value = 'error'
    errorText.value = error?.message || '护照加载失败'
  }
}

function rename() {
  uni.showModal({
    title: '修改昵称',
    editable: true,
    placeholderText: '1—50 个字符',
    content: me.nickname || '',
    success: async (res) => {
      if (!res.confirm) return
      const nickname = String(res.content || '').trim()
      if (!nickname) {
        uni.showToast({ title: '昵称不能为空', icon: 'none' })
        return
      }
      try {
        const profile = await updateMe({ nickname })
        Object.assign(me, profile)
        uni.showToast({ title: '昵称已更新', icon: 'none' })
      } catch {
        // 统一错误提示
      }
    }
  })
}

function openSpot(id) {
  uni.navigateTo({ url: `/pages/spots/detail?id=${id}` })
}

function closeCertificate() {
  certVisible.value = false
}

function fillRoundRect(ctx, x, y, w, h, r, fill) {
  const radius = Math.min(r, w / 2, h / 2)
  ctx.beginPath()
  ctx.moveTo(x + radius, y)
  ctx.lineTo(x + w - radius, y)
  ctx.quadraticCurveTo(x + w, y, x + w, y + radius)
  ctx.lineTo(x + w, y + h - radius)
  ctx.quadraticCurveTo(x + w, y + h, x + w - radius, y + h)
  ctx.lineTo(x + radius, y + h)
  ctx.quadraticCurveTo(x, y + h, x, y + h - radius)
  ctx.lineTo(x, y + radius)
  ctx.quadraticCurveTo(x, y, x + radius, y)
  ctx.closePath()
  ctx.fillStyle = fill
  ctx.fill()
}

function fitFont(ctx, text, maxWidth, startSize, weight, family) {
  let size = startSize
  ctx.font = `${weight} ${size}px ${family}`
  while (ctx.measureText(text).width > maxWidth && size > 22) {
    size -= 2
    ctx.font = `${weight} ${size}px ${family}`
  }
}

function wrapCentered(ctx, text, centerX, startY, maxWidth, lineHeight, maxLines) {
  const chars = Array.from(String(text || ''))
  const lines = []
  let line = ''
  for (let i = 0; i < chars.length; i += 1) {
    const next = line + chars[i]
    if (ctx.measureText(next).width > maxWidth && line) {
      lines.push(line)
      line = chars[i]
      if (lines.length === maxLines) break
    } else {
      line = next
    }
  }
  if (lines.length < maxLines && line) lines.push(line)
  lines.forEach((item, index) => ctx.fillText(item, centerX, startY + index * lineHeight))
  return lines.length
}

function drawCertificate() {
  if (typeof document === 'undefined') {
    uni.showToast({ title: '当前环境不支持生成证书', icon: 'none' })
    return
  }
  const canvas = document.createElement('canvas')
  const ctx = canvas.getContext('2d')
  if (!ctx) {
    uni.showToast({ title: '当前浏览器不支持 Canvas', icon: 'none' })
    return
  }
  const W = 750
  const stamps = stampNames.value
  const rows = Math.max(1, Math.ceil(stamps.length / 4))
  const stampsStartY = 640
  const afterStampsY = stampsStartY + rows * 156
  const quizY = afterStampsY + 18
  const footerLineY = quizY + 130 + 56
  const dateY = footerLineY + 56
  const footerY = dateY + 42
  const H = footerY + 112
  canvas.width = W
  canvas.height = H
  const sans = '"Microsoft YaHei", "PingFang SC", sans-serif'
  const serif = '"Songti SC", "STSong", "SimSun", serif'

  // 宣纸底色与双层边框
  ctx.fillStyle = '#f7f3ea'
  ctx.fillRect(0, 0, W, H)
  ctx.strokeStyle = '#0b3c5d'
  ctx.lineWidth = 4
  ctx.strokeRect(28, 28, W - 56, H - 56)
  ctx.strokeStyle = '#c99a4b'
  ctx.lineWidth = 1.5
  ctx.strokeRect(40, 40, W - 80, H - 80)
  ctx.fillStyle = '#0b3c5d'
  ctx.fillRect(40, 40, W - 80, 10)

  ctx.textAlign = 'center'
  ctx.textBaseline = 'alphabetic'
  ctx.fillStyle = '#1f7a6e'
  ctx.font = `700 25px ${sans}`
  ctx.fillText('刺桐寻宝 · 泉州世遗研学', W / 2, 104)
  ctx.fillStyle = '#0b3c5d'
  ctx.font = `700 68px ${serif}`
  ctx.fillText('研学通关证书', W / 2, 206)
  ctx.fillStyle = '#c99a4b'
  ctx.font = `700 18px ${sans}`
  ctx.fillText('CERTIFICATE  OF  STUDY  JOURNEY', W / 2, 246)
  ctx.strokeStyle = '#c99a4b'
  ctx.lineWidth = 2
  ctx.beginPath()
  ctx.moveTo(190, 276)
  ctx.lineTo(W - 190, 276)
  ctx.stroke()

  ctx.fillStyle = '#6b7280'
  ctx.font = `24px ${sans}`
  ctx.fillText('兹 证 明', W / 2, 336)
  const nickname = me.nickname || '研学同学'
  fitFont(ctx, nickname, 580, 54, 700, serif)
  ctx.fillStyle = '#0b3c5d'
  ctx.fillText(nickname, W / 2, 408)
  const nameWidth = Math.min(580, Math.max(160, ctx.measureText(nickname).width + 60))
  ctx.fillStyle = '#c99a4b'
  ctx.fillRect(W / 2 - nameWidth / 2, 428, nameWidth, 2)
  ctx.fillStyle = '#374151'
  ctx.font = `24px ${sans}`
  ctx.fillText(`已完成 ${stampedCount.value} / ${totalSpots.value || '—'} 个泉州世遗研学点位盖章`, W / 2, 488)
  ctx.fillText(`通关进度 ${progress.value}% · 已收藏 ${favorites.value.length} 个心愿点位`, W / 2, 530)

  ctx.fillStyle = '#0b3c5d'
  ctx.font = `700 30px ${serif}`
  ctx.fillText('我 的 研 学 印 章', W / 2, 606)

  if (!stamps.length) {
    ctx.fillStyle = '#9ca3af'
    ctx.font = `24px ${sans}`
    ctx.fillText('还没有印章：走到点位 500 米内，在详情页点「到这里盖章」', W / 2, stampsStartY + 60)
    ctx.fillText('让泉州世遗在你的护照上留下第一枚印章吧', W / 2, stampsStartY + 92)
  } else {
    stamps.forEach((name, index) => {
      const row = Math.floor(index / 4)
      const col = index % 4
      const cx = 135 + col * 160
      const cy = stampsStartY + 52 + row * 156
      ctx.beginPath()
      ctx.arc(cx, cy, 46, 0, Math.PI * 2)
      ctx.fillStyle = '#b23a2b'
      ctx.fill()
      ctx.strokeStyle = '#f7f3ea'
      ctx.lineWidth = 3
      ctx.beginPath()
      ctx.arc(cx, cy, 36, 0, Math.PI * 2)
      ctx.stroke()
      ctx.fillStyle = '#fff8ef'
      ctx.font = `700 38px ${serif}`
      ctx.fillText('泉', cx, cy + 13)
      ctx.fillStyle = '#0b3c5d'
      ctx.font = `700 20px ${sans}`
      wrapCentered(ctx, name, cx, cy + 78, 150, 26, 2)
    })
  }

  // 小测成绩（本地学习档案）
  fillRoundRect(ctx, 70, quizY, W - 140, 130, 20, '#eef4f1')
  ctx.fillStyle = '#1f7a6e'
  ctx.font = `700 23px ${sans}`
  ctx.fillText('研 学 小 测', W / 2, quizY + 44)
  ctx.fillStyle = '#0b3c5d'
  ctx.font = `700 27px ${sans}`
  const currentStats = quizStats.value
  const quizLine = currentStats.attempts
    ? `最佳 ${currentStats.bestCorrect}/${currentStats.bestTotal} · 已挑战 ${currentStats.attempts} 轮 · 累计答对 ${currentStats.totalCorrect} 题`
    : '尚未挑战：到点位详情页的「研学小测」试试吧'
  ctx.fillText(quizLine, W / 2, quizY + 88)
  ctx.fillStyle = '#6b7280'
  ctx.font = `17px ${sans}`
  ctx.fillText('成绩来自本机学习档案，不计入护照进度', W / 2, quizY + 114)

  ctx.strokeStyle = '#d8d2c4'
  ctx.lineWidth = 1.5
  ctx.beginPath()
  ctx.moveTo(90, footerLineY)
  ctx.lineTo(W - 90, footerLineY)
  ctx.stroke()
  const now = new Date()
  ctx.fillStyle = '#4b5563'
  ctx.font = `22px ${sans}`
  ctx.fillText(`${now.getFullYear()} 年 ${now.getMonth() + 1} 月 ${now.getDate()} 日`, W / 2, dateY)
  ctx.fillStyle = '#9ca3af'
  ctx.font = `18px ${sans}`
  ctx.fillText('刺桐寻宝 · 泉州世遗研学 · 我的研学护照生成', W / 2, footerY)
  ctx.fillStyle = '#c99a4b'
  ctx.font = `700 18px ${sans}`
  ctx.fillText('踏 遍 世 遗 · 读 懂 泉 州', W / 2, H - 50)

  return canvas.toDataURL('image/png')
}

function openAchievements() {
  uni.navigateTo({ url: '/pages/achievements/achievements' })
}

function openCertificate() {
  try {
    quizStats.value = readQuizStats()
    const url = drawCertificate()
    if (!url) return
    certDataUrl.value = url
    const safeName = (me.nickname || '研学同学').replace(/[\\/:*?"<>|]/g, '_').slice(0, 20)
    const now = new Date()
    const stamp = `${now.getFullYear()}${String(now.getMonth() + 1).padStart(2, '0')}${String(now.getDate()).padStart(2, '0')}`
    certFileName.value = `刺桐寻宝-研学通关证书-${safeName}-${stamp}.png`
    certVisible.value = true
  } catch (error) {
    uni.showToast({ title: '证书生成失败，请稍后重试', icon: 'none' })
  }
}

onShow(load)
</script>

<style scoped>
.page {
  min-height: 100vh;
  padding: 24px 18px 40px;
  box-sizing: border-box;
  background: #f7f3ea;
}

.tip {
  padding: 18px;
  background: #fff;
  border-radius: 14px;
  color: #4b5563;
  font-size: 14px;
}

.tip--error {
  display: flex;
  justify-content: space-between;
  border: 1px solid #f3b5ad;
  background: #fff5f4;
}

.tip__retry {
  color: #e76f51;
  font-weight: 700;
}

.profile {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 16px;
  background: #0b3c5d;
  border-radius: 16px;
}

.profile__avatar {
  width: 52px;
  height: 52px;
  border-radius: 16px;
  background: #e76f51;
  color: #fff;
  font-size: 22px;
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
}

.profile__info {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.profile__name {
  color: #f7f3ea;
  font-size: 18px;
  font-weight: 700;
}

.profile__meta {
  color: #a9c6d6;
  font-size: 11px;
}

.profile__edit {
  color: #e9c46a;
  font-size: 13px;
  font-weight: 700;
}

.stats {
  display: flex;
  gap: 10px;
  margin-top: 14px;
}

.stat {
  flex: 1;
  padding: 14px 12px;
  background: #fff;
  border-radius: 14px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.stat__num {
  color: #0b3c5d;
  font-size: 20px;
  font-weight: 700;
}

.stat__label {
  color: #6b7280;
  font-size: 12px;
}

.section {
  margin-top: 20px;
}

.section__title {
  display: block;
  color: #0b3c5d;
  font-size: 16px;
  font-weight: 700;
  margin-bottom: 12px;
}

.empty {
  padding: 16px;
  background: #fff;
  border-radius: 12px;
  color: #9ca3af;
  font-size: 13px;
  line-height: 1.7;
}

.stamps {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}

.stamp {
  width: calc(33.33% - 7px);
  box-sizing: border-box;
  padding: 12px 8px;
  background: #fff;
  border: 1px dashed #c9b48a;
  border-radius: 12px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
}

.stamp__seal {
  width: 34px;
  height: 34px;
  border-radius: 50%;
  background: #c0392b;
  color: #fff;
  font-size: 16px;
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
}

.stamp__name {
  color: #374151;
  font-size: 12px;
  text-align: center;
}

.stamp__time {
  color: #b8b2a6;
  font-size: 10px;
}

.fav {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px;
  background: #fff;
  border-radius: 12px;
  margin-bottom: 10px;
}

.fav__cover {
  width: 56px;
  height: 56px;
  border-radius: 10px;
  background: #e5e0d5;
}

.fav__body {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.fav__name {
  color: #0b3c5d;
  font-size: 15px;
  font-weight: 700;
}

.fav__meta {
  color: #9ca3af;
  font-size: 12px;
}

.fav__arrow {
  color: #b8b2a6;
  font-size: 22px;
}

.footer {
  margin-top: 26px;
}

.footer__text {
  color: #9ca3af;
  font-size: 12px;
  line-height: 1.7;
}

.cert-card {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-top: 20px;
  padding: 16px;
  border-radius: 16px;
  background: linear-gradient(135deg, #0b3c5d, #1f7a6e);
}

.cert-card__body {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.cert-card__title {
  color: #f7f3ea;
  font-size: 16px;
  font-weight: 700;
}

.cert-card__sub {
  color: #cfe3dc;
  font-size: 11px;
  line-height: 1.6;
}

.cert-card__quiz {
  color: #e9c46a;
  font-size: 11px;
  font-weight: 700;
}

.cert-card__btn {
  flex-shrink: 0;
  padding: 10px 12px;
  border-radius: 999px;
  background: #f7f3ea;
  color: #0b3c5d;
  font-size: 13px;
  font-weight: 700;
}

.cert-modal {
  position: fixed;
  inset: 0;
  z-index: 1000;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
  box-sizing: border-box;
  background: rgba(11, 32, 45, 0.72);
}

.cert-modal__card {
  width: 100%;
  max-width: 460px;
  max-height: 92vh;
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 12px;
  box-sizing: border-box;
  border-radius: 18px;
  background: #fffdf9;
}

.cert-modal__scroll {
  max-height: 68vh;
  overflow-y: auto;
  border-radius: 12px;
  background: #f7f3ea;
}

.cert-modal__img {
  display: block;
  width: 100%;
}

.cert-modal__hint {
  color: #6b7280;
  font-size: 11px;
  line-height: 1.5;
  text-align: center;
}

.cert-modal__actions {
  display: flex;
  gap: 10px;
}

.cert-modal__btn {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  height: 42px;
  border-radius: 11px;
  background: #f7f3ea;
  color: #0b3c5d;
  font-size: 14px;
  font-weight: 700;
  text-decoration: none;
}

.cert-modal__btn--primary {
  background: #0b3c5d;
  color: #fff;
}
</style>
