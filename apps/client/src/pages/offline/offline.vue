<!--
  pages/offline/offline.vue：离线研学包。
  职责：一键缓存全部上架点位+讲解词+个人/任务摘要到本机；展示缓存时间/点位/讲解词数量；
  清除缓存与离线使用说明。弱网/无网时首页与详情自动回退离线包。
-->
<template>
  <view class="page">
    <view class="hero">
      <text class="hero__eyebrow">📥 离线研学包 · 弱网也能读讲解</text>
      <text class="hero__title">出发前点一下，把泉州世遗讲解装进手机</text>
      <text class="hero__sub">缓存 16 个上架点位、全部讲解词与个人研学摘要。校园 Wi-Fi 先下载，景区信号差时仍可查看路线点位与讲解词；打卡、AI 问答和小测需要联网。</text>
    </view>

    <view v-if="building" class="panel panel--busy">
      <text class="panel__title">正在下载离线研学包…</text>
      <view class="bar"><view class="bar__fill" :style="{ width: progressPercent + '%' }" /></view>
      <text class="panel__progress">{{ progressText }}</text>
      <text class="panel__hint">请保持网络连接，约 1—2 秒完成；关闭页面会中断下载。</text>
    </view>

    <view v-else-if="summary" class="panel">
      <view class="status-row">
        <view class="status-icon">✅</view>
        <view class="status-body">
          <text class="panel__title">离线包已就绪</text>
          <text class="panel__sub">保存于 {{ summary.savedAt }} · {{ summary.nickname || '研学同学' }}</text>
        </view>
      </view>
      <view class="grid">
        <view class="cell"><text class="cell__num">{{ summary.spotCount }}</text><text class="cell__label">点位</text></view>
        <view class="cell"><text class="cell__num">{{ summary.guideCount }}</text><text class="cell__label">讲解词</text></view>
        <view class="cell"><text class="cell__num">{{ summary.taskCount }}</text><text class="cell__label">小组任务</text></view>
        <view class="cell"><text class="cell__num">{{ summary.favoriteCount }}</text><text class="cell__label">收藏摘要</text></view>
      </view>
      <view class="actions">
        <view class="btn btn--primary" @click="build">🔄 更新离线包</view>
        <view class="btn" @click="clear">清除缓存</view>
      </view>
      <text class="panel__hint">离线包占用约 {{ usageKb }} KB · 建议在 Wi-Fi 下更新</text>
      <text v-if="notice" class="notice">{{ notice }}</text>
    </view>

    <view v-else class="panel panel--empty">
      <text class="empty-icon">📦</text>
      <text class="panel__title">还没有离线研学包</text>
      <text class="panel__sub">联网时点击下方按钮，下载后即使后端暂时不可用，也能在首页和点位详情阅读缓存内容。</text>
      <view class="actions">
        <view class="btn btn--primary" @click="build">⬇ 下载离线研学包</view>
      </view>
      <text v-if="notice" class="notice notice--error">{{ notice }}</text>
    </view>

    <view class="install">
      <text class="install__title">📲 安装到手机桌面（PWA）</text>
      <text class="install__text">Android Chrome / Edge：浏览器菜单 →「安装应用」或「添加到主屏幕」；iPhone Safari：点分享 →「添加到主屏幕」。安装后像 App 一样启动；断网仍可打开已缓存的应用外壳与离线研学包。</text>
      <view v-if="pwa.installAvailable" class="install__btn" @click="installPwa">⬇ 立即安装到桌面</view>
      <text v-else class="install__state">{{ pwa.standalone ? '✅ 当前已在独立应用模式运行' : '若浏览器没有弹出安装按钮，请用浏览器菜单手动「添加到主屏幕」；不安装也可直接使用离线研学包' }}</text>
      <text v-if="pwa.updateReady" class="install__state">🔄 发现新版本，更新会在下次打开时生效；也可点击浏览器顶部更新提示</text>
    </view>

    <view class="tips">
      <text class="tips__title">使用说明</text>
      <text class="tips__item">1. 下载后首页与点位详情在接口不可用时会自动切到离线内容，并显示「离线研学包」提示条。</text>
      <text class="tips__item">2. 离线包保存在当前浏览器 localStorage，不跨设备同步；换手机或清浏览器缓存后需重新下载。</text>
      <text class="tips__item">3. 盖章打卡依赖实时定位与后端校验，离线时不会伪造成功；请联网后再打卡。</text>
      <text class="tips__item">4. 生产的 PWA 外壳（应用页面/图标）由 Service Worker 缓存，可添加到手机桌面。</text>
    </view>
  </view>
</template>

<script setup>
import { computed, reactive, ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import { buildOfflinePack, clearOfflinePack, offlineSummary } from '../../utils/offlinePack.js'
import { getPwaState, promptPwaInstall } from '../../utils/pwa.js'

const summary = ref(null)
const building = ref(false)
const progressCurrent = ref(0)
const progressTotal = ref(16)
const progressLabel = ref('')
const notice = ref('')
const pwa = reactive({ installAvailable: false, updateReady: false, standalone: false })
const usageKb = computed(() => Math.max(1, Math.round(((summary.value?.bytes || 0) / 1024) * 10) / 10))

const progressPercent = computed(() => {
  if (!progressTotal.value) return 0
  return Math.min(100, Math.round((progressCurrent.value / progressTotal.value) * 100))
})
const progressText = computed(() => `${progressLabel.value}（${progressCurrent.value}/${progressTotal.value}）`)

function refreshSummary() {
  summary.value = offlineSummary()
  Object.assign(pwa, getPwaState())
}

async function installPwa() {
  const result = await promptPwaInstall()
  Object.assign(pwa, getPwaState())
  if (result === 'accepted') uni.showToast({ title: '已提交安装，请在桌面查看', icon: 'none' })
}

async function build() {
  if (building.value) return
  building.value = true
  notice.value = ''
  progressCurrent.value = 0
  progressTotal.value = 16
  progressLabel.value = '准备中'
  try {
    const pack = await buildOfflinePack((current, total, name) => {
      progressCurrent.value = current
      progressTotal.value = total || 16
      progressLabel.value = name || '缓存中'
    })
    summary.value = offlineSummary()
    notice.value = `离线包已更新：${pack.spots.length} 个点位与讲解词已保存到本机`
    uni.showToast({ title: '离线研学包已下载完成', icon: 'none' })
  } catch (error) {
    notice.value = error?.message || '离线包下载失败，请检查网络后重试'
    uni.showToast({ title: String(notice.value).slice(0, 40), icon: 'none' })
  } finally {
    building.value = false
  }
}

function clear() {
  uni.showModal({
    title: '清除离线研学包',
    content: '清除后无网时首页和详情将不能回退离线内容，确定清除？',
    confirmText: '清除',
    success(res) {
      if (!res.confirm) return
      clearOfflinePack()
      notice.value = '已清除离线研学包'
      refreshSummary()
    }
  })
}

onShow(() => {
  refreshSummary()
  if (typeof window !== 'undefined') {
    window.addEventListener('haisi-pwa-installable', refreshSummary)
  }
})
</script>

<style scoped>
.page { min-height: 100vh; padding: 18px 16px 40px; box-sizing: border-box; background: #f7f3ea; }
.hero { padding: 20px 18px; border-radius: 18px; background: linear-gradient(135deg, #0b3c5d, #1f7a6e); color: #f7f3ea; }
.hero__eyebrow { display: block; color: #f2d191; font-size: 12px; font-weight: 700; letter-spacing: 0.06em; }
.hero__title { display: block; margin-top: 8px; font-size: 23px; font-weight: 700; line-height: 1.45; font-family: "Songti SC", serif; }
.hero__sub { display: block; margin-top: 8px; color: #d5e8e1; font-size: 12px; line-height: 1.75; }
.panel { margin-top: 14px; padding: 17px 16px; border-radius: 16px; background: #fff; }
.panel--busy { border: 1px solid #eadcba; background: linear-gradient(150deg, #fffdf8, #f8fbf5); }
.panel--empty { text-align: center; padding: 24px 18px; }
.panel__title { display: block; color: #0b3c5d; font-size: 16px; font-weight: 700; }
.panel__sub { display: block; margin-top: 5px; color: #7b8790; font-size: 12px; line-height: 1.65; }
.panel__progress { display: block; margin-top: 9px; color: #1f6b58; font-size: 12px; font-weight: 700; }
.panel__hint { display: block; margin-top: 8px; color: #9ca3af; font-size: 11px; line-height: 1.6; }
.bar { margin-top: 12px; height: 12px; border-radius: 999px; background: #edf0ea; overflow: hidden; }
.bar__fill { height: 100%; border-radius: 999px; background: linear-gradient(90deg, #0b3c5d, #2b9a87); transition: width 0.2s; }
.status-row { display: flex; align-items: center; gap: 11px; }
.status-icon { width: 42px; height: 42px; line-height: 42px; text-align: center; border-radius: 50%; background: #e8f4ec; color: #1f7a6e; font-size: 20px; }
.status-body { flex: 1; min-width: 0; }
.grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; margin-top: 13px; }
.cell { text-align: center; padding: 9px 3px; border-radius: 10px; background: #f8f6f0; border: 1px solid #eee7da; }
.cell__num { display: block; color: #0b3c5d; font-size: 20px; font-weight: 700; line-height: 1.25; }
.cell__label { display: block; margin-top: 2px; color: #8b97a3; font-size: 10.5px; }
.actions { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 13px; }
.btn { flex: 1; min-width: 120px; padding: 11px 10px; border-radius: 12px; text-align: center; background: #f7f3ea; color: #0b3c5d; font-size: 13px; font-weight: 700; }
.btn--primary { background: #0b3c5d; color: #f7f3ea; }
.empty-icon { display: block; font-size: 35px; margin-bottom: 6px; }
.notice { display: block; margin-top: 9px; color: #1f7a6e; font-size: 11px; line-height: 1.6; }
.notice--error { color: #b45309; }
.tips { margin-top: 10px; padding: 14px 16px; border-radius: 16px; background: #fff; border: 1px solid #ece5d8; }
.tips__title { display: block; color: #0b3c5d; font-size: 13px; font-weight: 700; margin-bottom: 5px; }
.tips__item { display: block; color: #7b8790; font-size: 11.5px; line-height: 1.75; }
.install { margin-top: 10px; padding: 14px 16px; border-radius: 16px; background: linear-gradient(145deg, #eef7f3, #fff9ee); border: 1px solid #d6e4d8; }
.install__title { display: block; color: #0b3c5d; font-size: 14px; font-weight: 700; }
.install__text { display: block; margin-top: 6px; color: #54676a; font-size: 12px; line-height: 1.7; }
.install__btn { display: inline-block; margin-top: 9px; padding: 9px 16px; border-radius: 999px; background: #0b3c5d; color: #f7f3ea; font-size: 12.5px; font-weight: 700; }
.install__state { display: block; margin-top: 8px; color: #7c8a83; font-size: 11px; line-height: 1.6; }
</style>
