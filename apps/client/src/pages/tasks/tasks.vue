<!--
  pages/tasks/tasks.vue：学生的小组研学任务。

  职责：输入老师给的 6 位邀请码加入小组任务；展示我加入的任务、
  小组逐站打卡进度（由真实盖章记录派生）、每站是否已点亮与我的盖章；
  点站点点位可去详情/盖章，返回本页 onShow 自动刷新进度。
-->
<template>
  <view class="page">
    <view class="hero">
      <text class="hero__eyebrow">小组研学任务</text>
      <text class="hero__title">和小组一起走完这条研学线</text>
      <text class="hero__sub">输入老师给的 6 位邀请码加入小组；组里任何一位同学盖章，这一站就会点亮。把进度拿给老师看吧。</text>
    </view>

    <view class="join">
      <input
        v-model="code"
        class="join__input"
        maxlength="6"
        placeholder="输入 6 位邀请码，例如 AB3K9P"
        :disabled="joining"
        @input="joinError = ''"
        @confirm="join"
      />
      <button class="join__btn" :disabled="joining || code.trim().length !== 6" @click="join">
        {{ joining ? '加入中…' : '加入小组' }}
      </button>
    </view>
    <text v-if="joinError" class="join-error">{{ joinError }}</text>

    <view v-if="state === 'loading'" class="tip">正在加载我的小组任务…</view>
    <view v-else-if="state === 'error'" class="tip tip--error">
      {{ loadError }}
      <text class="retry" @click="load">重试</text>
    </view>
    <view v-else-if="!tasks.length" class="empty">
      还没有加入小组任务。把老师给的 6 位邀请码填到上面的输入框，点「加入小组」即可开始。
    </view>

    <view v-else class="task-list">
      <view
        v-for="task in tasks"
        :key="task.id"
        class="task"
        :class="{ 'task--closed': task.status !== 1 || task.overdue }"
      >
        <view class="task__head">
          <view class="task__titles">
            <text class="task__group">{{ task.group_name }}</text>
            <text class="task__title">{{ task.title }}</text>
          </view>
          <text class="task__badge" :class="badgeClass(task)">{{ statusText(task) }}</text>
        </view>

        <view class="progress"><view class="progress__bar" :style="{ width: task.progress_percent + '%' }" /></view>
        <view class="task__meta">
          <text>小组进度 {{ task.completed_spots }}/{{ task.total_spots }} 站（{{ task.progress_percent }}%）</text>
          <text>我的盖章 {{ task.my_done_count }} 站</text>
        </view>
        <text class="task__deadline">
          {{ task.deadline ? `截止 ${task.deadline.slice(0, 16)}${task.overdue ? '（已截止）' : ''}` : '不设截止时间' }} · {{ task.members_count }} 位组员
        </text>

        <view class="stops">
          <view
            v-for="(spot, index) in task.spots"
            :key="spot.id"
            class="stop"
            :class="{ 'stop--done': spot.qualified, 'stop--mine': spot.my_done }"
            @click="openSpot(spot.id)"
          >
            <text class="stop__no">{{ index + 1 }}</text>
            <view class="stop__body">
              <text class="stop__name">{{ spot.name }}</text>
              <text class="stop__sub">{{ spot.district }} · {{ spot.category }}{{ spot.my_done ? ' · 我已盖章' : spot.done ? ' · 组员已盖章' : '' }}</text>
            </view>
            <text class="stop__status">{{ spot.qualified ? '✅ 已达标' : spot.done ? `⏳ ${spot.stamped_count}/${spot.required_members} 人` : '⚪ 未打卡' }}</text>
          </view>
        </view>

        <text v-if="task.recent_checkin_time" class="task__recent">最近打卡：{{ task.recent_checkin_time.slice(5, 16) }}（{{ task.active_members }} 位组员已参与）</text>
        <text class="task__hint">邀请码 {{ task.join_code }} · {{ (task.min_active_members || 1) > 1 ? `每站至少 ${task.min_active_members} 人打卡才达标 · ` : '' }}点击点位可看详情并去盖章；进度在组员之间共享。</text>
      </view>
    </view>
  </view>
</template>

<script setup>
import { ref } from 'vue'
import { onLoad, onShow } from '@dcloudio/uni-app'
import { fetchMyTasks, joinStudyTask } from '../../api/index.js'

const code = ref('')
const joining = ref(false)
const joinError = ref('')
const tasks = ref([])
const state = ref('loading')
const loadError = ref('')

function statusText(task) {
  if (task.status !== 1) return '已结束'
  if (task.overdue) return '已截止'
  return '进行中'
}

function badgeClass(task) {
  if (task.status !== 1) return 'task__badge--closed'
  if (task.overdue) return 'task__badge--overdue'
  return 'task__badge--active'
}

// 递增请求序号：onShow、重试、加入成功后刷新可能并发，只让最新一次响应落地
let loadSeq = 0

async function load() {
  const seq = ++loadSeq
  state.value = 'loading'
  loadError.value = ''
  try {
    const data = await fetchMyTasks({ showError: false })
    if (seq !== loadSeq) return
    tasks.value = data.list || []
    state.value = 'ready'
  } catch (error) {
    if (seq !== loadSeq) return
    state.value = 'error'
    loadError.value = error?.message || '小组任务加载失败'
  }
}

async function join() {
  const value = code.value.trim().toUpperCase()
  if (value.length !== 6) {
    joinError.value = '请输入 6 位邀请码'
    return
  }
  if (joining.value) return
  joining.value = true
  joinError.value = ''
  try {
    const task = await joinStudyTask(value, { showError: false })
    code.value = ''
    uni.showToast({ title: `已加入「${task.group_name}」`, icon: 'none' })
    await load()
  } catch (error) {
    joinError.value = error?.message || '加入失败，请检查邀请码'
  } finally {
    joining.value = false
  }
}

function openSpot(id) {
  uni.navigateTo({ url: `/pages/spots/detail?id=${id}` })
}

onLoad((query) => {
  const invite = String(query?.code || '').trim().toUpperCase()
  if (/^[A-Z0-9]{6}$/.test(invite)) {
    code.value = invite
    replaceAutoJoin(invite)
  }
})

let autoJoinTried = ''
async function replaceAutoJoin(invite) {
  if (autoJoinTried === invite) return
  autoJoinTried = invite
  uni.showToast({ title: `已带入邀请码 ${invite}，请点「加入小组」`, icon: 'none' })
}

onShow(load)
</script>

<style scoped>
.page {
  min-height: 100vh;
  padding: 18px 16px 44px;
  box-sizing: border-box;
  background: #f7f3ea;
}
.hero {
  padding: 20px 18px;
  border-radius: 18px;
  background: linear-gradient(135deg, #0b3c5d, #1f7a6e);
}
.hero__eyebrow {
  display: block;
  color: #e9c46a;
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.08em;
}
.hero__title {
  display: block;
  margin-top: 8px;
  color: #f7f3ea;
  font-size: 25px;
  font-weight: 700;
  line-height: 1.4;
  font-family: "Songti SC", serif;
}
.hero__sub {
  display: block;
  margin-top: 8px;
  color: #cfe3dc;
  font-size: 12px;
  line-height: 1.7;
}
.join {
  display: flex;
  gap: 8px;
  margin-top: 14px;
  padding: 12px;
  background: #fff;
  border-radius: 14px;
}
.join__input {
  flex: 1;
  min-width: 0;
  height: 44px;
  padding: 0 12px;
  box-sizing: border-box;
  border-radius: 10px;
  border: 1px solid #e5e0d5;
  background: #fdfbf7;
  color: #0b3c5d;
  font-size: 16px;
  font-weight: 700;
  letter-spacing: 0.08em;
}
.join__btn {
  flex-shrink: 0;
  margin: 0;
  height: 44px;
  padding: 0 14px;
  line-height: 44px;
  border: none;
  border-radius: 10px;
  background: #0b3c5d;
  color: #f7f3ea;
  font-size: 14px;
  font-weight: 700;
}
.join__btn[disabled] {
  opacity: 0.5;
}
.join-error {
  display: block;
  margin: 8px 4px 0;
  color: #b91c1c;
  font-size: 12px;
}
.tip {
  margin-top: 16px;
  padding: 18px;
  border-radius: 14px;
  background: #fff;
  color: #6b7280;
  font-size: 13px;
  text-align: center;
}
.tip--error {
  color: #b91c1c;
}
.retry {
  color: #1f7a6e;
  font-weight: 700;
  margin-left: 4px;
}
.empty {
  margin-top: 16px;
  padding: 24px 18px;
  border-radius: 14px;
  background: #fff;
  color: #6b7280;
  font-size: 13px;
  line-height: 1.8;
  text-align: center;
}
.task {
  margin-top: 14px;
  padding: 15px;
  border-radius: 16px;
  background: #fff;
  border: 1px solid #ece7db;
}
.task--closed {
  opacity: 0.78;
}
.task__head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
}
.task__titles {
  flex: 1;
  min-width: 0;
}
.task__group {
  display: block;
  color: #1f7a6e;
  font-size: 12px;
  font-weight: 700;
}
.task__title {
  display: block;
  margin-top: 3px;
  color: #0b3c5d;
  font-size: 18px;
  font-weight: 700;
  font-family: "Songti SC", serif;
  line-height: 1.45;
}
.task__badge {
  flex-shrink: 0;
  padding: 3px 9px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 700;
}
.task__badge--active {
  background: #e8f5ee;
  color: #1f7a6e;
}
.task__badge--overdue {
  background: #fff1df;
  color: #b45309;
}
.task__badge--closed {
  background: #f3f4f6;
  color: #6b7280;
}
.progress {
  height: 9px;
  margin-top: 12px;
  border-radius: 999px;
  background: #f0ece1;
  overflow: hidden;
}
.progress__bar {
  height: 100%;
  border-radius: 999px;
  background: linear-gradient(90deg, #1f7a6e, #2a9d8f);
}
.task__meta {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  margin-top: 8px;
  color: #0b3c5d;
  font-size: 12px;
  font-weight: 700;
}
.task__deadline {
  display: block;
  margin-top: 4px;
  color: #9ca3af;
  font-size: 11px;
}
.stops {
  margin-top: 10px;
  border-top: 1px dashed #e5e0d5;
}
.stop {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 0;
  border-bottom: 1px solid #f1ece1;
}
.stop__no {
  flex-shrink: 0;
  width: 24px;
  height: 24px;
  line-height: 24px;
  text-align: center;
  border-radius: 50%;
  background: #ece7db;
  color: #9ca3af;
  font-size: 12px;
  font-weight: 700;
}
.stop--done .stop__no,
.stop--mine .stop__no {
  background: #1f7a6e;
  color: #fff;
}
.stop__body {
  flex: 1;
  min-width: 0;
}
.stop__name {
  display: block;
  color: #0b3c5d;
  font-size: 14px;
  font-weight: 700;
}
.stop__sub {
  display: block;
  margin-top: 2px;
  color: #9ca3af;
  font-size: 11px;
  line-height: 1.5;
}
.stop__status {
  flex-shrink: 0;
  color: #6b7280;
  font-size: 11px;
  font-weight: 700;
}
.stop--done .stop__status {
  color: #1f7a6e;
}
.task__recent {
  display: block;
  margin-top: 10px;
  color: #4b5563;
  font-size: 12px;
}
.task__hint {
  display: block;
  margin-top: 6px;
  color: #9ca3af;
  font-size: 11px;
  line-height: 1.6;
}
</style>
