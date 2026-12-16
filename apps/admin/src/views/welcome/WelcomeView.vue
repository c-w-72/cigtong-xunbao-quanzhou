<!--
  WelcomeView.vue：登录后的教师工作台（原脚手架说明页已替换）。

  职责：一屏看清五组数据——学生/点位/讲解词/盖章/AI 问答，近 7 天盖章趋势，
  点位热度 Top5，以及最近盖章与最近 AI 问答；右上角顺带显示后端连通状态。
  依赖：api/index.js 的 fetchDashboard 与 fetchHealth；由 router 的 /welcome 渲染，外层是 AdminLayout。
  被谁依赖：router 默认重定向指向这里，403/404 的“回首页”也回到这里。
-->
<template>
  <section class="dashboard">
    <!-- 顶部：标题 + 服务状态 + 刷新 -->
    <header class="dashboard__head">
      <div>
        <p class="eyebrow">TEACHER WORKBENCH</p>
        <h1>教师工作台</h1>
        <p class="lead">{{ today }} · 数据实时取自 7 张业务表</p>
      </div>
      <div class="head__actions">
        <span class="health" :class="healthOk === false ? 'is-down' : healthOk ? 'is-ok' : 'is-wait'">
          <i class="health__dot" />
          {{ healthOk === false ? '后端未连通' : healthOk ? '服务正常' : '检测中' }}
        </span>
        <el-button type="primary" :loading="loading" :disabled="loading" @click="load">刷新数据</el-button>
      </div>
    </header>

    <el-alert
      v-if="error"
      class="dashboard__error"
      :title="error"
      type="error"
      :closable="false"
      show-icon
    />

    <!-- 五张统计卡 -->
    <div class="stat-grid">
      <article v-for="card in cards" :key="card.label" class="stat">
        <span class="stat__label">{{ card.label }}</span>
        <strong class="stat__value">{{ card.value }}</strong>
        <span class="stat__hint">{{ card.hint }}</span>
      </article>
    </div>

    <!-- 趋势 + 热度 -->
    <div class="panel-grid">
      <section class="panel">
        <header class="panel__head">
          <h2>近 7 天盖章</h2>
          <span class="panel__meta">合计 {{ weekTotal }} 次</span>
        </header>
        <div class="trend" v-loading="loading">
          <div v-for="item in trend" :key="item.date" class="trend__col">
            <span class="trend__count">{{ item.count }}</span>
            <div class="trend__track">
              <div class="trend__fill" :style="{ height: barHeight(item.count) }" />
            </div>
            <span class="trend__date">{{ item.date.slice(5) }}</span>
          </div>
        </div>
      </section>

      <section class="panel">
        <header class="panel__head">
          <h2>点位热度 Top5</h2>
          <router-link to="/checkins">盖章记录 →</router-link>
        </header>
        <ol v-if="topSpots.length" class="rank">
          <li v-for="(spot, index) in topSpots" :key="spot.id">
            <span class="rank__no">{{ index + 1 }}</span>
            <strong class="rank__name">{{ spot.name }}</strong>
            <em class="rank__count">{{ spot.count }} 次</em>
          </li>
        </ol>
        <p v-else class="empty">还没有盖章数据，学生完成第一次盖章后会出现在这里。</p>
      </section>
    </div>

    <!-- 最近记录：盖章 + AI -->
    <div class="panel-grid">
      <section class="panel">
        <header class="panel__head">
          <h2>最近盖章</h2>
          <router-link to="/checkins">全部 →</router-link>
        </header>
        <el-table :data="recentCheckins" size="small" v-loading="loading">
          <el-table-column prop="nickname" label="学生" width="130" show-overflow-tooltip />
          <el-table-column prop="spot_name" label="点位" min-width="140" show-overflow-tooltip />
          <el-table-column label="距离" width="90">
            <template #default="{ row }">{{ row.distance_m }} m</template>
          </el-table-column>
          <el-table-column prop="checkin_time" label="时间" width="160" />
          <template #empty><span class="empty">暂无盖章记录</span></template>
        </el-table>
      </section>

      <section class="panel">
        <header class="panel__head">
          <h2>最近 AI 问答</h2>
          <router-link to="/ai-logs">全部 →</router-link>
        </header>
        <el-table
          :data="recentAiLogs"
          size="small"
          v-loading="loading"
          class="table--clickable"
          @row-click="openAiDetail"
        >
          <el-table-column prop="question" label="问题" min-width="180" show-overflow-tooltip />
          <el-table-column label="点位" width="120">
            <template #default="{ row }">{{ row.spot_name || '库外提问' }}</template>
          </el-table-column>
          <el-table-column label="差评" width="80">
            <template #default="{ row }">
              <el-tag v-if="row.is_bad" type="danger" size="small">差评</el-tag>
              <span v-else class="muted">—</span>
            </template>
          </el-table-column>
          <template #empty><span class="empty">暂无问答记录</span></template>
        </el-table>
      </section>
    </div>

    <el-dialog v-model="detailVisible" title="问答详情" width="680px">
      <el-descriptions v-if="detail" :column="2" border size="small">
        <el-descriptions-item label="记录 ID">{{ detail.id }}</el-descriptions-item>
        <el-descriptions-item label="点位">{{ detail.spot_name || '库外提问' }}</el-descriptions-item>
        <el-descriptions-item label="provider">{{ detail.provider }}</el-descriptions-item>
        <el-descriptions-item label="model">{{ detail.model }}</el-descriptions-item>
        <el-descriptions-item label="差评">
          <el-tag v-if="detail.is_bad" type="danger" size="small">差评</el-tag>
          <span v-else class="muted">未标</span>
        </el-descriptions-item>
        <el-descriptions-item label="错误摘要">{{ detail.error_msg || '无' }}</el-descriptions-item>
        <el-descriptions-item label="提问" :span="2">{{ detail.question }}</el-descriptions-item>
        <el-descriptions-item label="回答" :span="2">
          <span class="answer-text">{{ detail.answer || '（模型未返回内容）' }}</span>
        </el-descriptions-item>
      </el-descriptions>
      <template #footer>
        <el-button
          :type="detail?.is_bad ? 'success' : 'danger'"
          plain
          :loading="detailBusy"
          :disabled="detailBusy"
          @click="toggleDetailBad(!detail?.is_bad)"
        >{{ detail?.is_bad ? '取消差评' : '标差评' }}</el-button>
        <el-button :disabled="detailBusy" @click="detailVisible = false">关闭</el-button>
      </template>
    </el-dialog>

    <p class="footnote">
      口径：统计全部来自现有 7 张表，不新增表；趋势按东八区自然日聚合；设备号在管理端只展示脱敏值。
    </p>
  </section>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { fetchAiLog, fetchDashboard, fetchHealth, markAiLogBad } from '../../api'

const loading = ref(false)
const error = ref('')
const healthOk = ref(null)
const data = ref({ counts: {}, trend: [], top_spots: [], recent_checkins: [], recent_ai_logs: [] })

const today = new Intl.DateTimeFormat('zh-CN', { dateStyle: 'long' }).format(new Date())

const counts = computed(() => data.value.counts || {})
const cards = computed(() => [
  { label: '学生总数', value: counts.value.students ?? '—', hint: '按设备自动建档' },
  { label: '已上架点位', value: counts.value.spots_published ?? '—', hint: `全部 ${counts.value.spots ?? 0} 个` },
  { label: '讲解词', value: counts.value.guides ?? '—', hint: '供学生端详情阅读' },
  { label: '盖章记录', value: counts.value.checkins ?? '—', hint: `收藏 ${counts.value.favorites ?? 0} 次` },
  { label: 'AI 问答', value: counts.value.ai_logs ?? '—', hint: `差评 ${counts.value.bad_logs ?? 0} 条` }
])

const trend = computed(() => data.value.trend || [])
const weekTotal = computed(() => trend.value.reduce((sum, item) => sum + (item.count || 0), 0))
const maxTrend = computed(() => Math.max(1, ...trend.value.map((item) => item.count || 0)))
const topSpots = computed(() => data.value.top_spots || [])
const recentCheckins = computed(() => data.value.recent_checkins || [])
const recentAiLogs = computed(() => data.value.recent_ai_logs || [])
const detailVisible = ref(false)
const detail = ref(null)
const detailBusy = ref(false)

/** 柱子高度：至少 4%，避免 0 次时完全看不见。 */
function barHeight(count) {
  return `${Math.max(4, Math.round(((count || 0) / maxTrend.value) * 100))}%`
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const [summary, health] = await Promise.all([
      fetchDashboard(),
      fetchHealth().catch(() => null)
    ])
    data.value = summary || {}
    healthOk.value = health?.db === 'ok'
  } catch (err) {
    error.value = err?.message || '工作台数据加载失败，请确认后端已启动'
  } finally {
    loading.value = false
  }
}

async function openAiDetail(row) {
  if (detailBusy.value) return
  detailBusy.value = true
  try {
    detail.value = await fetchAiLog(row.id)
    detailVisible.value = true
  } catch {
    // 失败提示已由 request.js 统一处理
  } finally {
    detailBusy.value = false
  }
}

async function toggleDetailBad(isBad) {
  if (detailBusy.value || !detail.value) return
  detailBusy.value = true
  try {
    await markAiLogBad(detail.value.id, isBad)
    detail.value.is_bad = isBad ? 1 : 0
    ElMessage.success(isBad ? '已标差评' : '已取消差评')
    await load()
  } catch {
    // 失败提示已由 request.js 统一处理
  } finally {
    detailBusy.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.dashboard {
  max-width: 1180px;
}

.dashboard__head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 16px;
}

.eyebrow {
  color: var(--color-secondary);
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.18em;
}

h1 {
  margin-top: 6px;
  color: var(--color-primary);
  font-family: "Songti SC", "STSong", serif;
  font-size: 32px;
}

.lead {
  margin-top: 8px;
  color: var(--color-muted);
  font-size: 14px;
}

.head__actions {
  display: flex;
  align-items: center;
  gap: 12px;
  padding-bottom: 6px;
}

.health {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 10px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 600;
  line-height: 1.4;
}

.health__dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: currentColor;
}

.health.is-ok {
  background: #e4f5ec;
  color: #1f7a4d;
}

.health.is-down {
  background: #fdeceb;
  color: #b42318;
}

.health.is-wait {
  background: #f1ece2;
  color: var(--color-muted);
}

.dashboard__error {
  margin-top: 18px;
}

.stat-grid {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 14px;
  margin-top: 22px;
}

.stat {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 18px 18px 16px;
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-card);
}

.stat__label {
  color: var(--color-muted);
  font-size: 13px;
}

.stat__value {
  color: var(--color-primary);
  font-size: 30px;
  font-variant-numeric: tabular-nums;
  line-height: 1.1;
}

.stat__hint {
  color: var(--color-muted);
  font-size: 12px;
}

.panel-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.05fr) minmax(0, 1fr);
  gap: 16px;
  margin-top: 16px;
}

.panel {
  padding: 18px 20px 20px;
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-card);
  min-width: 0;
}

.panel__head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 14px;
}

.panel__head h2 {
  color: var(--color-primary);
  font-size: 17px;
}

.panel__meta {
  color: var(--color-muted);
  font-size: 13px;
}

.panel__head a {
  color: var(--color-secondary);
  font-size: 13px;
  text-decoration: none;
}

.trend {
  display: flex;
  align-items: flex-end;
  gap: 10px;
  height: 180px;
  padding-top: 8px;
}

.trend__col {
  display: flex;
  flex: 1;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  height: 100%;
}

.trend__count {
  color: var(--color-muted);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}

.trend__track {
  display: flex;
  flex: 1;
  align-items: flex-end;
  width: 100%;
  max-width: 46px;
  background: #f1ece2;
  border-radius: 6px;
  overflow: hidden;
}

.trend__fill {
  width: 100%;
  background: linear-gradient(180deg, var(--color-secondary), #1f7f74);
  border-radius: 6px 6px 0 0;
  transition: height 0.25s ease;
}

.trend__date {
  color: var(--color-muted);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}

.rank {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.rank li {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 12px;
  background: #fbf8f1;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
}

.rank__no {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 22px;
  height: 22px;
  background: var(--color-primary);
  border-radius: 50%;
  color: #fff;
  font-size: 12px;
  font-weight: 700;
}

.rank__name {
  flex: 1;
  overflow: hidden;
  color: var(--color-primary);
  font-size: 14px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.rank__count {
  color: var(--color-muted);
  font-size: 13px;
  font-style: normal;
}

.empty {
  color: var(--color-muted);
  font-size: 13px;
}

.table--clickable :deep(.el-table__row) {
  cursor: pointer;
}

.answer-text {
  white-space: pre-wrap;
  word-break: break-word;
}

.muted {
  color: var(--color-muted);
}

.footnote {
  margin-top: 16px;
  color: var(--color-muted);
  font-size: 12px;
}

@media (max-width: 1080px) {
  .stat-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .panel-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
