<!-- pages/review/review.vue：错题本 + 个性化复习计划（v1.8） -->
<template>
  <view class="page">
    <view class="hero">
      <text class="hero__eyebrow">📕 错题本 · 个性化复习</text>
      <text class="hero__title">把做错的小题，变成下一次的得分点</text>
      <text class="hero__sub">从最近云端小测中自动收集错题；点「AI 同点位再练」重新生成 3 道同类题，巩固薄弱点位。</text>
    </view>
    <view v-if="state === 'loading'" class="tip">正在整理错题本…</view>
    <view v-else-if="state === 'error'" class="tip tip--error">
      <text>{{ errorText }}</text><text class="retry" @click="load">重试</text>
    </view>
    <template v-else>
      <view class="plan" v-if="data.count">
        <text class="plan__title">🎯 今日复习计划</text>
        <text v-for="line in data.review_plan" :key="line" class="plan__line">• {{ line }}</text>
        <view class="plan__spots">
          <text v-for="spot in data.spots.slice(0, 6)" :key="spot.spot_id" class="spot-chip">{{ spot.spot_name }} · {{ spot.wrong_count }} 题</text>
        </view>
      </view>
      <view v-if="!data.count" class="empty">还没有可复习的错题。<text class="empty__link" @click="goQuiz">去做一轮小测</text></view>
      <view v-for="(item, index) in data.questions" :key="`${item.spot_id}-${index}`" class="q-card">
        <view class="q-head">
          <text class="q-spot">{{ item.spot_name }}</text>
          <text class="q-tag">{{ item.kind === 'pretrip' ? '行前预习' : '点位小测' }} · {{ (item.time || '').slice(5, 16) }}</text>
        </view>
        <text class="q-title">{{ index + 1 }}. {{ item.question }}</text>
        <view class="q-opts">
          <text v-for="(opt, oi) in item.options" :key="oi" class="q-opt" :class="{ 'q-opt--answer': oi === item.answer, 'q-opt--wrong': oi === item.picked && oi !== item.answer }">
            {{ 'ABCDEF'[oi] }}. {{ opt }}{{ oi === item.answer ? ' ✓' : (oi === item.picked ? ' ✗ 我的选择' : '') }}
          </text>
        </view>
        <text v-if="item.explain" class="q-explain">解析：{{ item.explain }}</text>
        <view class="q-actions">
          <text v-if="item.spot_id" class="q-btn" @click="openSpot(item.spot_id)">复习点位讲解</text>
          <text v-if="item.spot_id" class="q-btn q-btn--primary" @click="practiceSpot(item.spot_id)">AI 同点位再练一组</text>
        </view>
      </view>
    </template>
  </view>
</template>

<script setup>
import { ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import { fetchWrongQuestions } from '../../api/index.js'

const state = ref('loading')
const errorText = ref('')
const data = ref({ count: 0, questions: [], spots: [], review_plan: [] })

async function load() {
  state.value = 'loading'
  errorText.value = ''
  try {
    data.value = await fetchWrongQuestions({ showError: false })
    state.value = 'ok'
  } catch (error) {
    state.value = 'error'
    errorText.value = error?.message || '错题本加载失败'
  }
}
function openSpot(id) {
  uni.navigateTo({ url: `/pages/spots/detail?id=${id}` })
}
function practiceSpot(id) {
  uni.navigateTo({ url: `/pages/quiz/quiz?spot_id=${id}` })
}
function goQuiz() {
  uni.navigateTo({ url: '/pages/quiz/quiz?spot_id=83' })
}
onShow(load)
</script>

<style scoped>
.page { min-height: 100vh; padding: 18px 16px 40px; box-sizing: border-box; background: #f7f3ea; }
.hero { padding: 20px 18px; border-radius: 18px; background: linear-gradient(135deg, #0b3c5d, #1f7a6e); color: #f7f3ea; }
.hero__eyebrow { display: block; color: #f2d191; font-size: 12px; font-weight: 700; }
.hero__title { display: block; margin-top: 8px; font-size: 23px; font-weight: 700; line-height: 1.45; font-family: "Songti SC", serif; }
.hero__sub { display: block; margin-top: 8px; color: #d5e8e1; font-size: 12px; line-height: 1.7; }
.tip { margin-top: 16px; padding: 28px 16px; background: #fff; border-radius: 14px; color: #8b97a3; font-size: 13px; text-align: center; }
.tip--error { color: #b45309; }
.retry { margin-left: 8px; color: #0b3c5d; font-weight: 700; text-decoration: underline; }
.plan { margin-top: 14px; padding: 15px; border-radius: 16px; background: #fff7e6; border: 1px solid #ead6ae; }
.plan__title { display: block; color: #8a5a2a; font-size: 15px; font-weight: 700; margin-bottom: 6px; }
.plan__line { display: block; color: #5d4a2d; font-size: 12.5px; line-height: 1.75; }
.plan__spots { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }
.spot-chip { padding: 3px 9px; border-radius: 999px; background: #fff; border: 1px solid #e5d4b2; color: #8a5a2a; font-size: 11px; }
.empty { margin-top: 14px; padding: 26px 16px; border-radius: 15px; background: #fff; text-align: center; color: #7b8790; font-size: 13px; line-height: 1.7; }
.empty__link { color: #0b3c5d; font-weight: 700; margin-left: 4px; }
.q-card { margin-top: 12px; padding: 14px; border-radius: 15px; background: #fff; border: 1px solid #eae2d4; }
.q-head { display: flex; justify-content: space-between; gap: 8px; align-items: center; }
.q-spot { color: #8a3720; font-size: 13px; font-weight: 700; }
.q-tag { color: #9ca3af; font-size: 10.5px; }
.q-title { display: block; margin-top: 6px; color: #1f2937; font-size: 14px; font-weight: 700; line-height: 1.65; }
.q-opts { margin-top: 7px; display: flex; flex-direction: column; gap: 4px; }
.q-opt { padding: 5px 8px; border-radius: 8px; background: #faf7f0; color: #52606a; font-size: 12px; line-height: 1.55; }
.q-opt--answer { background: #eaf6ee; color: #1f6b48; font-weight: 700; }
.q-opt--wrong { background: #fff0ee; color: #b04532; text-decoration: line-through; }
.q-explain { display: block; margin-top: 8px; padding: 8px 9px; border-radius: 9px; background: #f6f8f4; color: #4d5f58; font-size: 12px; line-height: 1.65; }
.q-actions { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 9px; }
.q-btn { padding: 6px 11px; border-radius: 999px; background: #f4efe4; color: #0b3c5d; font-size: 11.5px; font-weight: 700; }
.q-btn--primary { background: #0b3c5d; color: #f7f3ea; }
</style>
