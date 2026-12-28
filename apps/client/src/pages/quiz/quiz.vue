<!--
  pages/quiz/quiz.vue：AI 研学小测（3 道单选题）。

  职责：进入页面后调用 POST /api/ai/quiz，按当前点位讲解词让大模型出 3 道单选；
  点选项立即判对错并展示解析；全部答完显示得分；可「再测一组」或返回点位。
  依赖：api/index.js 的 generateQuiz；utils/voice.js 的 stopSpeaking。
  路由参数：spot_id（必填，从点位详情页进入）。
  边界：出题失败展示页内错误态 + 重试；不给重复点击判分（picked >= 0 后锁定选项）。

  小测成绩仅本页自测，不写入数据库、不影响护照进度。
-->
<template>
  <view class="page">
    <view class="head">
      <text class="head__kicker">{{ kind === 'pretrip' ? '📝 行前预习小测' : 'AI 研学小测' }}{{ (pretripTitle || spotName) ? ` · ${pretripTitle || spotName}` : '' }}</text>
      <text class="head__title">{{ kind === 'pretrip' ? '出发前先热身，带着问题去现场' : '3 道小题，检验今天的收获' }}</text>
      <text class="head__sub">题目由 AI 依据本点位讲解词生成，选完立即判分并给解析。</text>
    </view>

    <view v-if="state === 'loading'" class="tip">AI 正在根据讲解词出题…</view>
    <view v-else-if="state === 'error'" class="tip tip--error">
      <text>{{ errorText }}</text>
      <text class="tip__retry" @click="load">重试</text>
    </view>

    <view v-else class="quiz">
      <view v-for="(item, qi) in questions" :key="`${round}-${qi}`" class="q">
        <text class="q__title">{{ qi + 1 }}. {{ item.q }}</text>
        <view
          v-for="(opt, oi) in item.options"
          :key="oi"
          class="opt"
          :class="optionClass(item, oi)"
          @click="choose(qi, oi)"
        >
          <text class="opt__key">{{ letters[oi] }}</text>
          <text class="opt__text">{{ opt }}</text>
        </view>
        <view
          v-if="item.picked >= 0"
          class="q__explain"
          :class="{ 'q__explain--wrong': item.picked !== item.answer }"
        >
          <text class="q__verdict">
            {{ item.picked === item.answer ? '✅ 回答正确' : `❌ 正确答案：${letters[item.answer]}` }}
          </text>
          <text class="q__explain-text">{{ item.explain }}</text>
        </view>
      </view>

      <view class="result">
        <text class="result__score">已答 {{ answered }} / {{ questions.length }} · 答对 {{ correctCount }}</text>
        <text v-if="answered === questions.length" class="result__done">
          {{ correctCount === questions.length ? '全对！你已经是这个点位的小讲解员了。' : '答错的题可以对照解析，再测一组巩固一下。' }}
        </text>
        <text v-if="cloudText" class="result__cloud">{{ cloudText }}</text>
        <view class="result__btns">
          <button class="btn btn--ghost" @click="load">再测一组</button>
          <button class="btn btn--primary" @click="backToSpot">返回点位</button>
        </view>
        <text class="result__note">小测成绩会同步云端（同时保留本机摘要用于离线证书），不计入盖章进度。</text>
      </view>
    </view>
  </view>
</template>

<script setup>
import { computed, ref } from 'vue'
import { onLoad, onUnload } from '@dcloudio/uni-app'
import { generateQuiz, postQuizAttempt } from '../../api/index.js'
import { stopSpeaking } from '../../utils/voice.js'
import { recordQuizAttempt } from '../../utils/quizStats.js'

const spotId = ref(0)
const spotName = ref('')
const questions = ref([])
const state = ref('loading')
const errorText = ref('')
const round = ref(0)
const kind = ref('quiz')
const pretripTitle = ref('')
const cloudText = ref('')
const letters = ['A', 'B', 'C', 'D']

// 递增请求序号：连续点「再测一组」时丢弃晚到的旧响应
let reqSeq = 0
// 每一轮（一次生成）只记一次成绩，避免重复点击或重复渲染把次数记多
let recordedRound = 0

const answered = computed(() => questions.value.filter((item) => item.picked >= 0).length)
const correctCount = computed(
  () => questions.value.filter((item) => item.picked >= 0 && item.picked === item.answer).length
)

async function load() {
  if (!spotId.value) return
  const current = ++reqSeq
  state.value = 'loading'
  errorText.value = ''
  try {
    const data = await generateQuiz(spotId.value, { showError: false })
    if (current !== reqSeq) return
    spotName.value = data.spot_name || spotName.value
    questions.value = (data.questions || []).map((item) => ({ ...item, picked: -1 }))
    round.value += 1
    state.value = 'ok'
    if (spotName.value) {
      uni.setNavigationBarTitle({ title: `${kind.value === 'pretrip' ? '行前预习' : '研学小测'} · ${spotName.value}` })
    }
  } catch (error) {
    if (current !== reqSeq) return
    state.value = 'error'
    errorText.value = error?.message || '出题失败，请稍后再试'
  }
}

function choose(qi, oi) {
  const item = questions.value[qi]
  if (!item || item.picked >= 0) return
  item.picked = oi
  if (questions.value.length && questions.value.every((question) => question.picked >= 0)) {
    if (recordedRound !== round.value) {
      recordedRound = round.value
      recordQuizAttempt({
        spotId: spotId.value,
        spotName: spotName.value,
        correct: correctCount.value,
        total: questions.value.length
      })
      saveCloud(correctCount.value, questions.value.length)
    }
  }
}

async function saveCloud(correct, total) {
  cloudText.value = '正在同步小测成绩到云端…'
  try {
    const data = await postQuizAttempt(
      {
        spot_id: spotId.value,
        spot_name: kind.value === 'pretrip' ? (pretripTitle.value || spotName.value) : spotName.value,
        kind: kind.value,
        correct,
        total,
        answers: questions.value.map((item) => ({
          q: item.q,
          options: item.options,
          picked: item.picked,
          answer: item.answer,
          explain: item.explain
        }))
      },
      { showError: false }
    )
    cloudText.value = `☁ 已同步云端 · 累计挑战 ${data.stats.attempts} 轮`
  } catch {
    cloudText.value = '已保存本机摘要；云端同步失败，可联网后再测一组'
  }
}

function optionClass(item, oi) {
  if (item.picked < 0) return ''
  if (oi === item.answer) return 'opt--right'
  if (oi === item.picked) return 'opt--wrong'
  return 'opt--dim'
}

function backToSpot() {
  uni.navigateBack()
}

onLoad((query) => {
  spotId.value = Number(query?.spot_id || 0)
  kind.value = query?.kind === 'pretrip' ? 'pretrip' : 'quiz'
  pretripTitle.value = query?.pretrip_title ? decodeURIComponent(String(query.pretrip_title)) : ''
  if (!spotId.value) {
    state.value = 'error'
    errorText.value = '缺少点位参数，请从点位详情页进入'
    return
  }
  load()
})

onUnload(() => {
  reqSeq += 1
  stopSpeaking()
})
</script>

<style scoped>
.page {
  min-height: 100vh;
  padding: 20px 18px 60px;
  box-sizing: border-box;
  background: #f7f3ea;
}

.head {
  background: #fff;
  border-radius: 16px;
  padding: 16px;
}

.head__kicker {
  display: block;
  color: #2a9d8f;
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.06em;
}

.head__title {
  display: block;
  margin-top: 8px;
  color: #0b3c5d;
  font-size: 21px;
  font-weight: 700;
  font-family: "Songti SC", serif;
}

.head__sub {
  display: block;
  margin-top: 8px;
  color: #6b7280;
  font-size: 13px;
  line-height: 1.7;
}

.tip {
  margin-top: 18px;
  padding: 18px;
  background: #fff;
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
  gap: 12px;
}

.tip__retry {
  color: #e76f51;
  font-weight: 700;
  white-space: nowrap;
}

.quiz {
  margin-top: 16px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.q {
  padding: 16px;
  background: #fff;
  border: 1px solid #ece6da;
  border-radius: 16px;
}

.q__title {
  display: block;
  color: #0b3c5d;
  font-size: 15px;
  font-weight: 700;
  line-height: 1.7;
}

.opt {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  margin-top: 10px;
  padding: 10px 12px;
  border: 1px solid #e5e0d5;
  border-radius: 12px;
  background: #faf8f3;
}

.opt__key {
  width: 22px;
  height: 22px;
  line-height: 22px;
  text-align: center;
  border-radius: 50%;
  background: #0b3c5d;
  color: #fff;
  font-size: 12px;
  font-weight: 700;
  flex-shrink: 0;
}

.opt__text {
  flex: 1;
  color: #374151;
  font-size: 14px;
  line-height: 1.6;
}

.opt--right {
  border-color: #2a9d8f;
  background: #eef8f5;
}

.opt--right .opt__key {
  background: #2a9d8f;
}

.opt--wrong {
  border-color: #e76f51;
  background: #fff1ec;
}

.opt--wrong .opt__key {
  background: #e76f51;
}

.opt--dim {
  opacity: 0.55;
}

.q__explain {
  margin-top: 12px;
  padding: 10px 12px;
  border-radius: 10px;
  background: #f1f8f6;
}

.q__explain--wrong {
  background: #fff6f2;
}

.q__verdict {
  display: block;
  color: #1f7a6e;
  font-size: 13px;
  font-weight: 700;
}

.q__explain--wrong .q__verdict {
  color: #c0392b;
}

.q__explain-text {
  display: block;
  margin-top: 4px;
  color: #4b5563;
  font-size: 13px;
  line-height: 1.7;
}

.result {
  padding: 16px;
  background: #fff;
  border-radius: 16px;
  border: 1px solid #ece6da;
}

.result__score {
  display: block;
  color: #0b3c5d;
  font-size: 16px;
  font-weight: 700;
}

.result__done {
  display: block;
  margin-top: 6px;
  color: #1f7a6e;
  font-size: 13px;
  line-height: 1.6;
}

.result__btns {
  display: flex;
  gap: 10px;
  margin-top: 14px;
}

.btn {
  flex: 1;
  margin: 0;
  height: 44px;
  line-height: 44px;
  border-radius: 12px;
  font-size: 14px;
  font-weight: 700;
  border: none;
  padding: 0;
}

.btn--primary {
  background: #0b3c5d;
  color: #f7f3ea;
}

.btn--ghost {
  background: #fff;
  color: #0b3c5d;
  border: 1px solid #d8d2c4;
}

.result__note {
  display: block;
  margin-top: 10px;
  color: #9ca3af;
  font-size: 11px;
  line-height: 1.5;
}
.result__cloud { display: block; margin-top: 8px; padding: 6px 9px; border-radius: 9px; background: #eef7f2; color: #1f6b58; font-size: 11.5px; line-height: 1.55; }
</style>
