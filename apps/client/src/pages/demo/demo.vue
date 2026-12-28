<!--
  pages/demo/demo.vue：v1.7 三分钟演示模式（教师 / 学生双角色 + 五步闭环 + 进度勾选）。
  用于答辩现场快速展示：切换角色 → 按步骤点击按钮 → 自动标记完成；进度保存在本机。
-->
<template>
  <view class="page">
    <view class="hero">
      <text class="hero__eyebrow">🎬 3 分钟演示模式</text>
      <text class="hero__title">一条研学任务，从发布到成长报告只需五步</text>
      <text class="hero__sub">选择你的演示角色，按顺序点击步骤按钮。教师端会在新窗口打开；学生端在当前手机页跳转。</text>
      <view class="roles">
        <view class="role" :class="{ 'role--on': role === 'teacher' }" @click="switchRole('teacher')">
          <text class="role__icon">👩‍🏫</text><text class="role__name">我是教师</text>
        </view>
        <view class="role" :class="{ 'role--on': role === 'student' }" @click="switchRole('student')">
          <text class="role__icon">🎒</text><text class="role__name">我是学生</text>
        </view>
      </view>
    </view>

    <view class="progress">
      <view class="progress__bar"><view class="progress__fill" :style="{ width: percent + '%' }" /></view>
      <text class="progress__text">已完成 {{ doneCount }} / {{ steps.length }} 步{{ doneCount === steps.length ? ' · 🎉 演示闭环完成！' : '' }}</text>
    </view>

    <view class="steps">
      <view v-for="(step, index) in steps" :key="step.key" class="step" :class="{ 'step--done': done.includes(step.key) }" @click="runStep(step)">
        <view class="step__no">{{ done.includes(step.key) ? '✓' : index + 1 }}</view>
        <view class="step__body">
          <text class="step__title">{{ step.title }}</text>
          <text class="step__desc">{{ step.desc }}</text>
          <text class="step__action">{{ step.actionLabel }} ›</text>
        </view>
      </view>
    </view>

    <view class="footer">
      <view class="footer__btn" @click="resetProgress">重置演示进度</view>
      <text class="footer__tip">演示小提示：教师端地址 {{ teacherUrl }}（默认账号 admin / Admin@123456）；演示数据为本地数据库中的小组任务。首次使用请看 README 或 docs/13。</text>
    </view>
  </view>
</template>

<script setup>
import { computed, ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'

const ROLE_KEY = 'haisi_demo_role_v1'
const PROGRESS_KEY = 'haisi_demo_progress_v1'
const role = ref('student')
const doneMap = ref({})
const teacherUrl = (() => {
  if (typeof window === 'undefined') return '教师端 5173 端口'
  const proto = window.location.protocol
  const host = window.location.hostname || 'localhost'
  return `${proto}//${host}:5173/tasks`
})()

const TEACHER_STEPS = [
  { key: 't1', title: '发布/复制一条小组任务', desc: '教师端「小组任务」→ 新建或复制任务，查看自动生成的 6 位邀请码与二维码邀请卡。', actionLabel: '打开教师端任务看板' },
  { key: 't2', title: '查看排行榜与公平规则', desc: '完成榜 / 参与榜 / 进步榜（近 7 天）；可设置每站至少 2 人打卡才达标。', actionLabel: '打开教师端任务看板' },
  { key: 't3', title: '查看学情与未打卡提醒', desc: '点「学情」查看逐站完成人、未打卡提醒清单、应到名单核对，并一键复制提醒。', actionLabel: '打开教师端任务看板' },
  { key: 't4', title: '生成 AI 报告并分享', desc: '在学情抽屉填写评价量规/评语，生成小组报告，设置有效期生成只读分享页并打印。', actionLabel: '打开教师端任务看板' },
  { key: 't5', title: '查看 AI / 小测观测', desc: '打开「AI / 小测观测」：查看成功率、耗时、Token 估算、易错点位与学生小测榜。', actionLabel: '打开教师端任务看板' }
]
const STUDENT_STEPS = [
  { key: 's1', title: '用邀请码加入小组任务', desc: '「我的 → 小组任务」输入教师给的 6 位邀请码；也可以扫教师邀请卡二维码自动带入。', actionLabel: '打开我的小组任务' },
  { key: 's2', title: '到站打卡 + 写观察笔记', desc: '到点位 500 米内盖章，顺手写一句观察并可选拍照；完成记录进入报告素材。', actionLabel: '打开盖章页（洛阳桥示例）' },
  { key: 's3', title: '行前/点位小测', desc: '答题后成绩自动上云；在「我的」可查看云端小测记录，下次更换设备也能同步。', actionLabel: '打开小测（洛阳桥示例）' },
  { key: 's4', title: 'AI 语音导游', desc: 'AI 小导游开启「语音导游模式」：点说话 → 自动发送 → 回答自动朗读；也支持多轮与会话历史。', actionLabel: '打开 AI 小导游' },
  { key: 's5', title: '生成勋章海报与成长报告', desc: '「勋章与成长报告」查看 9 枚勋章与 Canvas 足迹海报，生成 AI 成长报告并公开分享。', actionLabel: '打开勋章与成长报告' }
]
const steps = computed(() => (role.value === 'teacher' ? TEACHER_STEPS : STUDENT_STEPS))
const done = computed(() => doneMap.value[role.value] || [])
const doneCount = computed(() => done.value.length)
const percent = computed(() => (steps.value.length ? Math.round(doneCount.value / steps.value.length * 100) : 0))

function persist() {
  try { localStorage.setItem(PROGRESS_KEY, JSON.stringify(doneMap.value)); localStorage.setItem(ROLE_KEY, role.value) } catch { /* ignore */ }
}
function restore() {
  try {
    role.value = localStorage.getItem(ROLE_KEY) === 'teacher' ? 'teacher' : 'student'
    const parsed = JSON.parse(localStorage.getItem(PROGRESS_KEY) || '{}')
    doneMap.value = parsed && typeof parsed === 'object' ? parsed : {}
  } catch { /* ignore */ }
}
function switchRole(next) {
  role.value = next
  persist()
}
function markDone(key) {
  const current = [...(doneMap.value[role.value] || [])]
  if (!current.includes(key)) current.push(key)
  doneMap.value = { ...doneMap.value, [role.value]: current }
  persist()
}
function markAllTeacher() {
  // 教师端五个步骤都在同一页面，点击任意教师步骤即把教师演示链视为已体验；保留单步可读性
  if (role.value === 'teacher') {
    const current = new Set(doneMap.value.teacher || [])
    steps.value.forEach((item) => current.add(item.key))
    doneMap.value = { ...doneMap.value, teacher: Array.from(current) }
    persist()
  }
}
function openTeacher() {
  markAllTeacher()
  if (typeof window !== 'undefined') window.open(teacherUrl, '_blank', 'noopener')
  else uni.showToast({ title: '请在浏览器中打开教师端', icon: 'none' })
}
function openStudentPage(url) {
  uni.navigateTo({ url })
}
function runStep(step) {
  markDone(step.key)
  if (role.value === 'teacher') {
    openTeacher()
    return
  }
  const map = {
    s1: '/pages/tasks/tasks',
    s2: '/pages/checkin/checkin?id=83',
    s3: '/pages/quiz/quiz?spot_id=83&kind=pretrip&pretrip_title=' + encodeURIComponent('行前预习示例'),
    s4: '/pages/ai/chat?spot_id=83',
    s5: '/pages/achievements/achievements'
  }
  if (map[step.key]) openStudentPage(map[step.key])
}
function resetProgress() {
  doneMap.value = { ...doneMap.value, [role.value]: [] }
  persist()
  uni.showToast({ title: '已重置本角色演示进度', icon: 'none' })
}

onShow(restore)
</script>

<style scoped>
.page { min-height: 100vh; padding: 18px 16px 40px; box-sizing: border-box; background: #f7f3ea; }
.hero { padding: 20px 18px; border-radius: 18px; background: linear-gradient(135deg, #0b3c5d, #1f7a6e 60%, #a66a2c); color: #f7f3ea; }
.hero__eyebrow { display: block; color: #f2d191; font-size: 12px; font-weight: 700; letter-spacing: .06em; }
.hero__title { display: block; margin-top: 8px; font-size: 23px; font-weight: 700; line-height: 1.45; font-family: "Songti SC", serif; }
.hero__sub { display: block; margin-top: 8px; color: #d5e8e1; font-size: 12px; line-height: 1.7; }
.roles { display: grid; grid-template-columns: repeat(2, 1fr); gap: 10px; margin-top: 14px; }
.role { padding: 11px 8px; border-radius: 13px; background: rgba(255,255,255,.11); border: 1px solid rgba(255,255,255,.18); text-align: center; display: flex; align-items: center; justify-content: center; gap: 6px; }
.role--on { background: #f4d48f; color: #3f2a12; border-color: #f4d48f; }
.role__icon { font-size: 20px; }
.role__name { font-size: 13px; font-weight: 700; }
.progress { margin-top: 14px; padding: 13px 15px; border-radius: 14px; background: #fff; }
.progress__bar { height: 10px; border-radius: 999px; background: #edf0ea; overflow: hidden; }
.progress__fill { height: 100%; border-radius: 999px; background: linear-gradient(90deg, #0b3c5d, #2b9a87); transition: width .25s; }
.progress__text { display: block; margin-top: 7px; color: #52606a; font-size: 12px; }
.steps { margin-top: 12px; display: flex; flex-direction: column; gap: 9px; }
.step { display: flex; align-items: flex-start; gap: 11px; padding: 14px 13px; border-radius: 15px; background: #fff; border: 1px solid #ece5d8; }
.step--done { background: #f4faf5; border-color: #bfdcc8; }
.step__no { flex-shrink: 0; width: 28px; height: 28px; line-height: 28px; text-align: center; border-radius: 50%; background: #0b3c5d; color: #fff; font-size: 13px; font-weight: 700; }
.step--done .step__no { background: #1f7a6e; }
.step__body { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 4px; }
.step__title { color: #0b3c5d; font-size: 14.5px; font-weight: 700; line-height: 1.45; }
.step__desc { color: #6b7a85; font-size: 12px; line-height: 1.65; }
.step__action { color: #a66a2c; font-size: 12px; font-weight: 700; }
.footer { margin-top: 14px; padding: 12px 14px; border-radius: 14px; background: #fff; }
.footer__btn { display: inline-block; padding: 7px 12px; border-radius: 999px; background: #f7f3ea; color: #0b3c5d; font-size: 12px; font-weight: 700; }
.footer__tip { display: block; margin-top: 8px; color: #8b97a3; font-size: 11px; line-height: 1.7; }
</style>
