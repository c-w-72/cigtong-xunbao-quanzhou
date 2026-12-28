<!--
  pages/me/me.vue：v1.7 个人信息与成长中心（学生端“我的”）。
  聚合昵称/盖章/小测/任务摘要；统一进入护照、勋章与报告、小组任务、AI 对话、离线包、演示模式。
-->
<template>
  <view class="page">
    <view class="hero">
      <view class="hero__top">
        <view class="avatar">{{ (me.nickname || '研').slice(0, 1) }}</view>
        <view class="hero__body">
          <text class="hero__name">{{ me.nickname || '研学同学' }}</text>
          <text class="hero__sub">泉州世遗研学档案 · 已加入 {{ taskCount }} 个小组任务</text>
        </view>
        <view class="hero__edit" @click="editing = !editing">{{ editing ? '收起' : '改昵称' }}</view>
      </view>
      <view v-if="editing" class="edit-row">
        <input v-model="nicknameDraft" class="edit-input" maxlength="30" placeholder="输入你的昵称" />
        <view class="edit-btn" @click="saveNickname">保存</view>
      </view>
      <view class="hero__stats">
        <view class="hs"><text class="hs__num">{{ stampCount }}</text><text class="hs__label">盖章点位</text></view>
        <view class="hs"><text class="hs__num">{{ quizText }}</text><text class="hs__label">小测最佳</text></view>
        <view class="hs"><text class="hs__num">{{ completedTasks }}</text><text class="hs__label">完成小组任务</text></view>
      </view>
    </view>

    <view class="section">
      <text class="section__title">我的研学</text>
      <view class="grid">
        <view class="link-card link-card--passport" @click="go('/pages/passport/passport')">
          <text class="link-card__icon">🎫</text>
          <text class="link-card__title">研学护照</text>
          <text class="link-card__sub">印章墙 · 心愿收藏 · 通关证书</text>
        </view>
        <view class="link-card link-card--medal" @click="go('/pages/achievements/achievements')">
          <text class="link-card__icon">🏅</text>
          <text class="link-card__title">勋章与成长报告</text>
          <text class="link-card__sub">9 枚勋章 · 足迹海报 · AI 报告分享</text>
        </view>
        <view class="link-card" @click="go('/pages/tasks/tasks')">
          <text class="link-card__icon">🎯</text>
          <text class="link-card__title">小组研学任务</text>
          <text class="link-card__sub">邀请码加入 · 小组与个人进度</text>
        </view>
        <view class="link-card" @click="go('/pages/ai/chat')">
          <text class="link-card__icon">🤖</text>
          <text class="link-card__title">AI 小导游</text>
          <text class="link-card__sub">多轮会话 · 历史记录 · 语音导游</text>
        </view>
        <view class="link-card" @click="go('/pages/offline/offline')">
          <text class="link-card__icon">📥</text>
          <text class="link-card__title">离线研学包</text>
          <text class="link-card__sub">{{ offlineText }}</text>
        </view>
        <view class="link-card" @click="go('/pages/demo/demo')">
          <text class="link-card__icon">🎬</text>
          <text class="link-card__title">3 分钟演示模式</text>
          <text class="link-card__sub">教师 / 学生角色切换 · 五步闭环</text>
        </view>
      </view>
    </view>

    <view class="section">
      <text class="section__title">研学小测（云端同步）</text>
      <view v-if="!quiz.stats?.attempts" class="empty">还没有云端小测记录。完成点位小测或行前预习后会自动同步到这里。</view>
      <template v-else>
        <text class="quiz-summary">已完成 {{ quiz.stats.attempts }} 轮 · 最佳 {{ quiz.stats.best_text }} · 累计答对 {{ quiz.stats.total_correct }}/{{ quiz.stats.total_questions }} 题</text>
        <view v-for="item in quiz.recent.slice(0, 5)" :key="item.id" class="quiz-row">
          <text>{{ item.kind === 'pretrip' ? '行前预习' : '点位小测' }} · {{ item.spot_name }}</text>
          <text class="quiz-row__score">{{ item.correct }}/{{ item.total }}</text>
        </view>
      </template>
    </view>

    <view class="section">
      <text class="section__title">学习足迹摘要</text>
      <view class="mini-links">
        <text class="mini-link" @click="go('/pages/route/plan')">🧭 AI 路线与动态重排</text>
        <text class="mini-link" @click="go('/pages/vision/vision')">📷 拍照识景</text>
        <text class="mini-link" @click="go('/pages/index/index')">🏠 返回首页</text>
      </view>
    </view>
  </view>
</template>

<script setup>
import { computed, reactive, ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import { fetchMe, fetchMyCheckins, fetchMyQuizAttempts, fetchMyTasks, updateMe } from '../../api/index.js'
import { readQuizStats } from '../../utils/quizStats.js'
import { offlineSummary } from '../../utils/offlinePack.js'

const me = reactive({ nickname: '研学同学' })
const checkinCount = ref(0)
const taskCount = ref(0)
const completedTasks = ref(0)
const localQuiz = ref(readQuizStats())
const quiz = reactive({ stats: null, recent: [] })
const offline = ref(offlineSummary())
const editing = ref(false)
const nicknameDraft = ref('')
const stampCount = computed(() => checkinCount.value)
const quizText = computed(() => {
  const s = quiz.stats
  if (s && s.attempts) return s.best_text
  const l = localQuiz.value
  return l.attempts ? `${l.bestCorrect}/${l.bestTotal}` : '未挑战'
})
const offlineText = computed(() => {
  const s = offline.value
  return s ? `${s.spotCount} 点位 / ${s.guideCount} 讲解词 · ${s.savedAt} 更新` : '尚未下载，点击去下载'
})

async function load() {
  localQuiz.value = readQuizStats()
  offline.value = offlineSummary()
  try {
    const [profile, mine, tasks] = await Promise.all([
      fetchMe({ showError: false }),
      fetchMyCheckins({ page_size: 100 }, { showError: false }),
      fetchMyTasks({ showError: false })
    ])
    me.nickname = profile.nickname || '研学同学'
    nicknameDraft.value = me.nickname
    checkinCount.value = new Set((mine.list || []).map((item) => item.spot_id)).size
    const list = tasks.list || []
    taskCount.value = list.length
    completedTasks.value = list.filter((item) => item.progress_percent >= 100).length
  } catch {
    // 弱网不阻塞入口页；已有本机摘要仍可展示
  }
  try {
    const data = await fetchMyQuizAttempts({ showError: false })
    quiz.stats = data.stats
    quiz.recent = data.recent || []
  } catch {
    quiz.stats = null
    quiz.recent = []
  }
}

async function saveNickname() {
  const name = nicknameDraft.value.trim()
  if (!name) {
    uni.showToast({ title: '昵称不能为空', icon: 'none' })
    return
  }
  try {
    const updated = await updateMe({ nickname: name.slice(0, 30) })
    me.nickname = updated.nickname || name.slice(0, 30)
    editing.value = false
    uni.showToast({ title: '昵称已更新', icon: 'none' })
  } catch {
    // 请求错误由 request 拦截器提示
  }
}

function go(url) {
  uni.navigateTo({ url })
}

onShow(load)
</script>

<style scoped>
.page { min-height: 100vh; padding: 18px 16px 40px; box-sizing: border-box; background: #f7f3ea; }
.hero { padding: 20px 18px; border-radius: 18px; background: linear-gradient(135deg, #0b3c5d, #1f7a6e 65%, #a66a2c); color: #f7f3ea; }
.hero__top { display: flex; align-items: center; gap: 12px; }
.avatar { width: 48px; height: 48px; line-height: 48px; text-align: center; border-radius: 50%; background: #f4d48f; color: #47311a; font-size: 24px; font-weight: 700; flex-shrink: 0; }
.hero__body { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 4px; }
.hero__name { font-size: 21px; font-weight: 700; }
.hero__sub { color: #d5e8e1; font-size: 11.5px; line-height: 1.55; }
.hero__edit { flex-shrink: 0; padding: 5px 10px; border-radius: 999px; background: rgba(255,255,255,.15); font-size: 11.5px; }
.edit-row { display: flex; gap: 8px; margin-top: 10px; }
.edit-input { flex: 1; height: 38px; padding: 0 12px; border-radius: 10px; background: #fffdf8; color: #1f2937; font-size: 13px; box-sizing: border-box; }
.edit-btn { flex-shrink: 0; padding: 0 16px; line-height: 38px; border-radius: 10px; background: #f4d48f; color: #4a3216; font-size: 13px; font-weight: 700; }
.hero__stats { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin-top: 15px; }
.hs { padding: 9px 8px; border-radius: 12px; background: rgba(255,255,255,.12); text-align: center; display: flex; flex-direction: column; gap: 2px; }
.hs__num { font-size: 20px; font-weight: 700; color: #f8dc9d; }
.hs__label { font-size: 10.5px; color: #d5e8e1; }
.section { margin-top: 14px; padding: 15px 14px; border-radius: 16px; background: #fff; }
.section__title { display: block; color: #0b3c5d; font-size: 15px; font-weight: 700; margin-bottom: 10px; }
.grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 9px; }
.link-card { padding: 12px 11px 11px; border-radius: 13px; background: #fbf7ef; border: 1px solid #eee2cf; display: flex; flex-direction: column; gap: 3px; }
.link-card--passport { background: #f2f8f4; border-color: #d3e5d8; }
.link-card--medal { background: #fff7e6; border-color: #ecd6a8; }
.link-card__icon { font-size: 23px; }
.link-card__title { color: #0b3c5d; font-size: 13px; font-weight: 700; line-height: 1.4; }
.link-card__sub { color: #87929b; font-size: 10.5px; line-height: 1.5; }
.empty { color: #9ca3af; font-size: 12px; line-height: 1.7; }
.quiz-summary { display: block; color: #35566b; font-size: 12.5px; line-height: 1.6; margin-bottom: 6px; }
.quiz-row { display: flex; justify-content: space-between; gap: 10px; padding: 7px 0; border-bottom: 1px dashed #ede6db; color: #52606a; font-size: 12px; }
.quiz-row:last-child { border-bottom: 0; }
.quiz-row__score { color: #1f7a6e; font-weight: 700; }
.mini-links { display: flex; flex-wrap: wrap; gap: 8px; }
.mini-link { padding: 7px 11px; border-radius: 999px; background: #f7f3ea; color: #0b3c5d; font-size: 12px; font-weight: 600; }
</style>
