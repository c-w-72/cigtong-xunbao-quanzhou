<!--
  pages/route/plan.vue：AI 个性化研学路线。

  职责：收集兴趣与可支配时长 → POST /api/ai/route → 展示 AI 推荐的 2—6 站路线
  （每站理由、建议停留、点位摘要）→ 可跳点位详情或在地图上走整条路线。
  边界：只从当前上架点位里选；识别/规划失败有错误态与重试；规划不落库。
-->
<template>
  <view class="page">
    <view class="hero">
      <text class="hero__eyebrow">AI · 个性化研学路线</text>
      <text class="hero__title">告诉我兴趣和时间，AI 帮你排一条顺路的泉州研学线</text>
      <text class="hero__sub">从当前上架的 16 个点位中挑选并排序；已打卡后会自动避开点亮站点，按剩余时间重排下一段路线。</text>
    </view>

    <view v-if="doneSpots.length" class="replan">
      <text class="replan__eyebrow">🔁 动态重排 · 已点亮 {{ doneSpots.length }} 站</text>
      <text class="replan__title">我们看到了你的真实盖章进度，下一段路线会避开已去过的小组站点</text>
      <view class="replan__spots">
        <text v-for="spot in doneSpots.slice(0, 8)" :key="spot.spot_id" class="done-chip">✓ {{ spot.spot_name }}</text>
        <text v-if="doneSpots.length > 8" class="done-chip">+{{ doneSpots.length - 8 }}</text>
      </view>
      <view class="replan__toggle" @click="excludeDone = !excludeDone">
        <text>{{ excludeDone ? '☑' : '☐' }} 生成下一段时避开我已打卡的点位</text>
      </view>
      <text v-if="excludeDone && doneSpots.length >= 15" class="replan__hint">几乎已点亮全部点位，若未打卡点位不足 2 个请取消勾选后再规划。</text>
    </view>

    <view class="panel">
      <text class="panel__label">我的兴趣</text>
      <input
        v-model="interest"
        class="input"
        maxlength="120"
        placeholder="例如：古桥、拍照、寺庙、历史"
        :disabled="loading"
        @confirm="generate"
      />
      <view class="chips">
        <text
          v-for="item in PRESETS"
          :key="item"
          class="chip"
          :class="{ 'chip--on': interest === item }"
          @click="pickPreset(item)"
        >{{ item }}</text>
      </view>

      <text class="panel__label">我有多少时间</text>
      <view class="chips">
        <text
          v-for="h in HOURS"
          :key="h"
          class="chip"
          :class="{ 'chip--on': hours === h }"
          @click="hours = h"
        >{{ h }} 小时</text>
      </view>

      <button class="submit" :disabled="loading || !interest.trim()" @click="generate">
        {{ loading ? 'AI 正在挑点位、排顺序…' : (replanningActive ? '🔁 重排我的下一段路线' : '✨ 生成我的专属路线') }}
      </button>
      <text v-if="errorText" class="error">{{ errorText }}</text>
    </view>

    <view v-if="result" class="result">
      <view class="result__head">
        <text class="result__eyebrow">为你定制</text>
        <text class="result__title">{{ result.title }}</text>
        <text v-if="result.summary" class="result__summary">{{ result.summary }}</text>
        <view class="result__meta">
          <text>{{ result.stops.length }} 站</text>
          <text>建议停留约 {{ result.total_stay_minutes }} 分钟</text>
          <text>可支配 {{ result.hours }} 小时</text>
          <text v-if="result.replanned">已避开 {{ result.excluded_count }} 个已点亮站点</text>
        </view>
      </view>

      <view
        v-for="(stop, index) in result.stops"
        :key="stop.spot_id"
        class="stop"
        @click="openSpot(stop.spot_id)"
      >
        <view class="stop__no">{{ index + 1 }}</view>
        <view class="stop__body">
          <view class="stop__top">
            <text class="stop__name">{{ stop.spot_name }}</text>
            <text class="stop__stay">建议 {{ stop.stay_minutes }} 分钟</text>
          </view>
          <text class="stop__meta">{{ stop.spot.district }} · {{ stop.spot.category }}</text>
          <text class="stop__reason">{{ stop.reason }}</text>
        </view>
        <text class="stop__arrow">›</text>
      </view>

      <view class="result__actions">
        <view class="btn btn--primary" @click="openMap">🗺 在地图上查看整条路线</view>
        <view v-if="result.stops.length" class="btn btn--pretrip" @click="openPretrip">📝 行前预习小测（从首站开始）</view>
        <view class="btn" @click="generate">换一组再规划</view>
      </view>
      <text class="result__tip">AI 规划仅作参考：请以现场开放、交通与天气为准；规划结果不落库、不占护照进度。</text>
    </view>
  </view>
</template>

<script setup>
import { computed, ref } from 'vue'
import { onShow, onUnload } from '@dcloudio/uni-app'
import { fetchMyCheckins, generateRoutePlan } from '../../api/index.js'

const PRESETS = ['古桥与海丝', '拍照好看', '寺庙与信仰', '古城慢走', '石刻与历史', '亲子轻松游']
const HOURS = [1, 2, 3, 4, 6, 8]
const interest = ref('')
const hours = ref(2)
const loading = ref(false)
const errorText = ref('')
const result = ref(null)
const doneSpots = ref([])
const excludeDone = ref(true)
let reqSeq = 0

const replanningActive = computed(() => excludeDone.value && doneSpots.value.length > 0)

async function loadProgress() {
  try {
    const data = await fetchMyCheckins({ page: 1, page_size: 100 }, { showError: false })
    const unique = new Map()
    for (const item of data.list || []) {
      if (!unique.has(item.spot_id)) {
        unique.set(item.spot_id, { spot_id: item.spot_id, spot_name: item.spot_name })
      }
    }
    doneSpots.value = Array.from(unique.values())
  } catch {
    // 离线或未出行时不阻塞路线规划
  }
}

function pickPreset(text) {
  if (loading.value) return
  interest.value = text
}

async function generate() {
  const text = interest.value.trim()
  if (!text) {
    errorText.value = '先说说你的兴趣吧，例如古桥、拍照、寺庙'
    return
  }
  if (loading.value) return
  const seq = ++reqSeq
  loading.value = true
  errorText.value = ''
  try {
    const payload = { interest: text, hours: hours.value }
    if (excludeDone.value && doneSpots.value.length) {
      payload.exclude_spot_ids = doneSpots.value.map((spot) => spot.spot_id)
    }
    const data = await generateRoutePlan(payload, { showError: false })
    if (seq !== reqSeq) return
    result.value = data
  } catch (error) {
    if (seq !== reqSeq) return
    errorText.value = error?.message || '路线规划失败，请稍后再试'
  } finally {
    if (seq === reqSeq) loading.value = false
  }
}

function openSpot(id) {
  uni.navigateTo({ url: `/pages/spots/detail?id=${id}` })
}

function openMap() {
  if (!result.value) return
  const ids = result.value.stops.map((stop) => stop.spot_id).join(',')
  const title = encodeURIComponent(result.value.title || 'AI 规划路线')
  if (typeof window !== 'undefined' && window.location) {
    window.location.href = `/static/map/index.html?spots=${ids}&title=${title}`
    return
  }
  uni.showToast({ title: '请在 H5 中打开研学地图', icon: 'none' })
}

function openPretrip() {
  if (!result.value || !result.value.stops.length) return
  const first = result.value.stops[0]
  const title = encodeURIComponent(result.value.title || '行前预习')
  uni.navigateTo({
    url: `/pages/quiz/quiz?spot_id=${first.spot_id}&kind=pretrip&pretrip_title=${title}`
  })
}

onShow(() => {
  loadProgress()
})

onUnload(() => {
  reqSeq += 1
})
</script>

<style scoped>
.page {
  min-height: 100vh;
  padding: 18px 16px 40px;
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
  font-size: 24px;
  font-weight: 700;
  line-height: 1.45;
  font-family: "Songti SC", serif;
}
.hero__sub {
  display: block;
  margin-top: 8px;
  color: #cfe3dc;
  font-size: 12px;
  line-height: 1.7;
}
.panel {
  margin-top: 14px;
  padding: 16px;
  background: #fff;
  border-radius: 16px;
}
.panel__label {
  display: block;
  margin: 4px 0 8px;
  color: #0b3c5d;
  font-size: 13px;
  font-weight: 700;
}
.input {
  height: 44px;
  padding: 0 12px;
  border-radius: 10px;
  border: 1px solid #e5e0d5;
  background: #fdfbf7;
  color: #1f2937;
  font-size: 14px;
  box-sizing: border-box;
}
.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 10px 0 14px;
}
.chip {
  padding: 6px 11px;
  border-radius: 999px;
  border: 1px solid #e5e0d5;
  background: #f7f3ea;
  color: #4b5563;
  font-size: 12px;
  line-height: 1.4;
}
.chip--on {
  background: #1f7a6e;
  border-color: #1f7a6e;
  color: #fff;
  font-weight: 700;
}
.submit {
  width: 100%;
  margin-top: 4px;
  padding: 12px 0;
  border-radius: 12px;
  border: none;
  background: #0b3c5d;
  color: #f7f3ea;
  font-size: 15px;
  font-weight: 700;
  line-height: 1.5;
}
.submit[disabled] {
  opacity: 0.55;
}
.error {
  display: block;
  margin-top: 10px;
  color: #b91c1c;
  font-size: 12px;
  line-height: 1.6;
}
.result {
  margin-top: 16px;
  padding: 16px;
  background: #fff;
  border-radius: 16px;
}
.result__head {
  padding-bottom: 12px;
  border-bottom: 1px dashed #e5e0d5;
}
.result__eyebrow {
  display: block;
  color: #1f7a6e;
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.08em;
}
.result__title {
  display: block;
  margin-top: 4px;
  color: #0b3c5d;
  font-size: 21px;
  font-weight: 700;
  line-height: 1.45;
  font-family: "Songti SC", serif;
}
.result__summary {
  display: block;
  margin-top: 6px;
  color: #4b5563;
  font-size: 13px;
  line-height: 1.7;
}
.result__meta {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 10px;
}
.result__meta text {
  padding: 4px 9px;
  border-radius: 999px;
  background: #eef4f1;
  color: #1f7a6e;
  font-size: 11px;
  font-weight: 700;
}
.stop {
  display: flex;
  gap: 10px;
  align-items: flex-start;
  padding: 13px 0;
  border-bottom: 1px solid #f1ece1;
}
.stop__no {
  flex-shrink: 0;
  width: 28px;
  height: 28px;
  line-height: 28px;
  text-align: center;
  border-radius: 50%;
  background: #0b3c5d;
  color: #fff;
  font-size: 13px;
  font-weight: 700;
}
.stop__body {
  flex: 1;
  min-width: 0;
}
.stop__top {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
}
.stop__name {
  color: #0b3c5d;
  font-size: 16px;
  font-weight: 700;
}
.stop__stay {
  flex-shrink: 0;
  color: #c99a4b;
  font-size: 11px;
  font-weight: 700;
}
.stop__meta {
  display: block;
  margin-top: 2px;
  color: #9ca3af;
  font-size: 11px;
}
.stop__reason {
  display: block;
  margin-top: 6px;
  color: #4b5563;
  font-size: 13px;
  line-height: 1.65;
}
.stop__arrow {
  color: #c4bfb3;
  font-size: 20px;
}
.result__actions {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 14px;
}
.btn {
  padding: 12px 14px;
  border-radius: 12px;
  text-align: center;
  background: #f7f3ea;
  color: #0b3c5d;
  font-size: 14px;
  font-weight: 700;
}
.btn--primary {
  background: #0b3c5d;
  color: #f7f3ea;
}
.btn--pretrip {
  background: #fff7e6;
  color: #8a5a2a;
  border: 1px solid #ead6ae;
}
.result__tip {
  display: block;
  margin-top: 10px;
  color: #9ca3af;
  font-size: 11px;
  line-height: 1.6;
}
.replan {
  margin-top: 14px;
  padding: 14px 16px;
  border-radius: 16px;
  background: linear-gradient(135deg, #fff7e6, #f3faf4);
  border: 1px solid #eadcba;
}
.replan__eyebrow {
  display: block;
  color: #a66a1f;
  font-size: 12px;
  font-weight: 700;
}
.replan__title {
  display: block;
  margin-top: 4px;
  color: #4d3a23;
  font-size: 13px;
  line-height: 1.65;
}
.replan__spots {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 8px;
}
.done-chip {
  padding: 3px 9px;
  border-radius: 999px;
  background: #e8f4ec;
  border: 1px solid #bfdcc8;
  color: #236446;
  font-size: 11px;
}
.replan__toggle {
  margin-top: 10px;
  padding-top: 9px;
  border-top: 1px dashed #e4d6b8;
  color: #0b3c5d;
  font-size: 13px;
  font-weight: 700;
}
.replan__hint {
  display: block;
  margin-top: 6px;
  color: #a16207;
  font-size: 11px;
  line-height: 1.6;
}
</style>
