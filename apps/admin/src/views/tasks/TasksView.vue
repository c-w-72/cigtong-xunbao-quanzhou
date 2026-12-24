<!--
  TasksView.vue：教师端「小组任务 · 学情看板」。

  职责：发布小组研学任务（标题/小组/按主题路线或自定义点位顺序/截止时间）→
  生成 6 位邀请码；查看每个小组的实时进度（已完成站点、活跃成员、完成率）；
  打开学情详情看逐站完成人与成员个人完成数；结束/恢复/删除任务。
  依赖：api/index.js 的 fetchTasks/createTask/fetchTask/patchTaskStatus/deleteTask/fetchSpots。
  说明：进度由后端从 study_task_member × checkin 实时派生，不存冗余快照。
-->
<template>
  <section class="page">
    <header class="page__head">
      <div>
        <h1>小组研学任务 · 学情看板</h1>
        <p>发布路线任务 → 邀请码加入 → 实时学情；支持编辑/延期/复制、模板保存、排行榜与卡点分析、提醒清单和 AI 研学报告。</p>
      </div>
      <el-button type="primary" @click="openCreate">＋ 新建小组任务</el-button>
    </header>

    <div class="overview">
      <div class="ov">
        <span class="ov__label">任务总数</span>
        <strong class="ov__num">{{ overviewView.total_tasks }}</strong>
      </div>
      <div class="ov">
        <span class="ov__label">进行中 / 已截止</span>
        <strong class="ov__num">{{ overviewView.active_tasks }} <small>/ {{ overviewView.overdue_tasks }} 已逾期</small></strong>
      </div>
      <div class="ov">
        <span class="ov__label">参与人次 / 已打卡</span>
        <strong class="ov__num">{{ overviewView.total_members }} <small>/ {{ overviewView.active_members }} 人已打卡</small></strong>
      </div>
      <div class="ov">
        <span class="ov__label">平均完成度</span>
        <strong class="ov__num">{{ overviewView.avg_progress }}<small>%</small></strong>
      </div>
    </div>

    <div class="insight-grid">
      <section class="panel">
        <div class="panel__head">
          <h2>🏆 小组排行榜</h2>
          <span>按小组完成率 · 实时派生</span>
        </div>
        <div v-if="!analytics.leaderboard.length" class="panel-empty">发布任务并加入成员后，这里会出现小组排行。</div>
        <div v-else class="panel-scroll">
          <div v-for="item in analytics.leaderboard" :key="item.id" class="rank-row">
            <span class="rank-no" :class="{ 'rank-no--top': item.rank <= 3 }">{{ item.rank }}</span>
            <div class="rank-main">
              <strong>{{ item.group_name }}</strong>
              <small>{{ item.title }} · {{ item.completed_spots }}/{{ item.total_spots }} 站 · {{ item.active_members }}/{{ item.members_count }} 人打卡</small>
            </div>
            <div class="rank-bar">
              <div class="bar"><i :style="{ width: item.progress_percent + '%' }" /></div>
              <span>{{ item.progress_percent }}%</span>
            </div>
          </div>
        </div>
      </section>
      <section class="panel">
        <div class="panel__head">
          <h2>📊 各站点班级完成率</h2>
          <span>越低越是卡点</span>
        </div>
        <div v-if="!analytics.spot_stats.length" class="panel-empty">任务里的站点完成率会汇总到这里。</div>
        <div v-else class="panel-scroll">
          <div v-for="spot in analytics.spot_stats" :key="spot.spot_id" class="spot-stat-row">
            <div class="spot-stat-name">
              <strong>{{ spot.name }}</strong>
              <small>{{ spot.district }} · {{ spot.completed_tasks }}/{{ spot.assigned_tasks }} 个任务已点亮</small>
            </div>
            <div class="bar bar--wide"><i :class="{ 'bar--low': spot.completion_rate < 30 }" :style="{ width: spot.completion_rate + '%' }" /></div>
            <span class="rate-num">{{ spot.completion_rate }}%</span>
          </div>
        </div>
      </section>
    </div>

    <div class="card">
      <div class="toolbar">
        <el-select v-model="query.status" placeholder="全部状态" clearable style="width: 140px" @change="reload(1)">
          <el-option label="进行中" :value="1" />
          <el-option label="已结束" :value="0" />
        </el-select>
        <el-input
          v-model="query.keyword"
          placeholder="搜索任务标题 / 小组 / 邀请码"
          clearable
          style="width: 280px"
          @keyup.enter="reload(1)"
          @clear="reload(1)"
        />
        <el-button :loading="loading" @click="reload(1)">查询</el-button>
        <el-button text :disabled="loading" @click="refreshAll">刷新学情</el-button>
      </div>

      <el-table v-loading="loading" :data="rows" border stripe empty-text="还没有小组任务，点右上角「新建小组任务」开始">
        <el-table-column label="任务 / 小组" min-width="220">
          <template #default="{ row }">
            <div class="task-title">{{ row.title }}</div>
            <div class="task-group">{{ row.group_name }}<span v-if="row.created_by"> · 发布人 {{ row.created_by }}</span></div>
          </template>
        </el-table-column>
        <el-table-column label="研学路线（按顺序）" min-width="270">
          <template #default="{ row }">
            <span class="route-text">{{ routeText(row) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="邀请码" width="118" align="center">
          <template #default="{ row }">
            <span class="code">{{ row.join_code }}</span>
            <el-button link type="primary" size="small" @click="copyCode(row)">复制</el-button>
          </template>
        </el-table-column>
        <el-table-column label="小组进度" min-width="200">
          <template #default="{ row }">
            <el-progress :percentage="row.progress_percent" :stroke-width="10" :color="progressColor(row)" />
            <div class="progress-sub">{{ row.completed_spots }}/{{ row.total_spots }} 站 · {{ row.members_count }} 人（{{ row.active_members }} 人已打卡）</div>
          </template>
        </el-table-column>
        <el-table-column label="状态 / 截止" width="172">
          <template #default="{ row }">
            <el-tag :type="row.status !== 1 ? 'info' : row.overdue ? 'warning' : 'success'" size="small">{{ statusText(row) }}</el-tag>
            <div class="deadline">{{ row.deadline ? row.deadline.slice(0, 16) : '不设截止' }}</div>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="250" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="openDetail(row)">学情</el-button>
            <el-button link type="primary" :disabled="busyId !== ''" @click="openEdit(row)">编辑</el-button>
            <el-button link type="primary" :disabled="busyId !== ''" @click="openCopy(row)">复制</el-button>
            <el-button
              link
              :type="row.status === 1 ? 'warning' : 'success'"
              :loading="busyId === `s${row.id}`"
              :disabled="busyId !== ''"
              @click="toggleStatus(row)"
            >{{ row.status === 1 ? '结束' : '恢复' }}</el-button>
            <el-button
              link
              type="danger"
              :loading="busyId === `d${row.id}`"
              :disabled="busyId !== ''"
              @click="removeTask(row)"
            >删除</el-button>
          </template>
        </el-table-column>
      </el-table>

      <el-pagination
        class="pager"
        :disabled="loading"
        :current-page="query.page"
        :page-size="query.page_size"
        :total="total"
        :page-sizes="[10, 20, 50]"
        layout="total, sizes, prev, pager, next"
        @current-change="reload"
        @size-change="(size) => { query.page_size = size; reload(1) }"
      />
    </div>

    <el-dialog v-model="createVisible" :title="editingId ? '编辑小组任务 / 延期' : '新建小组研学任务'" width="660px" :close-on-click-modal="false">
      <el-alert
        v-if="editingId"
        type="info"
        :closable="false"
        show-icon
        title="编辑不会更改邀请码、任务状态和已加入成员；修改截止时间即可延期。"
        style="margin-bottom: 12px"
      />
      <el-form :model="form" label-width="92px">
        <el-form-item label="任务标题" required>
          <el-input v-model="form.title" maxlength="100" show-word-limit placeholder="例如：海丝桥梁线实地研学" />
        </el-form-item>
        <el-form-item label="小组名称" required>
          <el-input v-model="form.group_name" maxlength="50" placeholder="例如：第 1 组 / 海丝探桥小队" />
        </el-form-item>
        <el-form-item label="路线模板">
          <el-radio-group v-model="form.template" @change="applyTemplate">
            <el-radio-button v-for="item in presetList" :key="item.key" :value="item.key">{{ item.label }}</el-radio-button>
          <el-radio-button value="custom">自定义</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item v-if="!editingId" label="保存模板">
          <div class="tpl-row">
            <el-select v-model="templatePick" clearable placeholder="选择已保存的自定义模板" style="flex: 1" @change="loadSavedTemplate">
              <el-option v-for="tpl in savedTemplates" :key="tpl.id" :label="tpl.name" :value="tpl.id" />
            </el-select>
            <el-button @click="saveCurrentTemplate">💾 存为模板</el-button>
            <el-button v-if="templatePick" link type="danger" @click="deleteSavedTemplate">删除</el-button>
          </div>
          <div class="form-hint">模板保存在当前教师浏览器中，只记录表单设置，不保存邀请码。</div>
        </el-form-item>
        <el-form-item label="点位顺序" required>
          <el-select
            v-model="form.spot_ids"
            multiple
            filterable
            placeholder="选择点位（自定义时按点选顺序）"
            style="width: 100%"
            :disabled="form.template !== 'custom'"
          >
            <el-option v-for="spot in spotOptions" :key="spot.id" :label="`${spot.name}（${spot.district} · ${spot.category}）`" :value="spot.id" />
          </el-select>
          <div class="form-hint">{{ templateHint }}</div>
        </el-form-item>
        <el-form-item label="截止时间">
          <el-date-picker
            v-model="form.deadline"
            type="datetime"
            value-format="YYYY-MM-DD HH:mm:ss"
            placeholder="不设截止时间（可留空）"
            style="width: 100%"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="createVisible = false">取消</el-button>
        <el-button type="primary" :loading="creating" :disabled="creating" @click="submitCreate">{{ editingId ? '保存修改' : '发布任务并生成邀请码' }}</el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="detailVisible" :title="detail ? `${detail.group_name} · ${detail.title}` : '学情详情'" size="660px">
      <template v-if="detail">
        <div class="detail-top">
          <div>
            <span class="detail-label">邀请码</span>
            <strong class="detail-code">{{ detail.join_code }}</strong>
          </div>
          <el-tag :type="detail.status !== 1 ? 'info' : detail.overdue ? 'warning' : 'success'">{{ statusText(detail) }}</el-tag>
          <el-button size="small" :loading="detailLoading" @click="refreshDetail">刷新</el-button>
          <el-button size="small" type="primary" plain @click="openEdit(detail)">编辑 / 延期</el-button>
        </div>
        <el-progress :percentage="detail.progress_percent" :stroke-width="14" :color="progressColor(detail)" />
        <div class="detail-sub">
          小组已完成 {{ detail.completed_spots }}/{{ detail.total_spots }} 站 · {{ detail.members_count }} 位成员（{{ detail.active_members }} 人已打卡）·
          截止 {{ detail.deadline ? detail.deadline.slice(0, 16) : '不设' }}
        </div>

        <h3>逐站打卡情况</h3>
        <div v-for="(spot, index) in detail.spots" :key="spot.id" class="stop-row">
          <span class="stop-no" :class="{ 'stop-no--done': spot.done }">{{ index + 1 }}</span>
          <div class="stop-info">
            <strong>{{ spot.name }}</strong>
            <span>{{ spot.district }} · {{ spot.category }}</span>
          </div>
          <div class="stop-state">
            <el-tag :type="spot.done ? 'success' : 'info'" size="small">{{ spot.done ? '已点亮' : '未打卡' }}</el-tag>
            <div v-if="spot.done" class="done-by">{{ spot.done_by.join('、') }}</div>
          </div>
        </div>

        <h3>成员与个人完成</h3>
        <el-table :data="detail.members" size="small" border empty-text="还没有学生加入，把邀请码发给学生吧">
          <el-table-column prop="nickname" label="昵称" min-width="110" />
          <el-table-column prop="device_id" label="设备号（脱敏）" min-width="130" />
          <el-table-column prop="join_time" label="加入时间" width="155" />
          <el-table-column label="个人完成" width="100">
            <template #default="{ row }">{{ row.completed_spots }}/{{ detail.total_spots }} 站</template>
          </el-table-column>
        </el-table>

        <h3>未打卡提醒清单</h3>
        <div class="reminder-box">
          <div v-if="!detail.members.length" class="reminder-empty">还没有学生加入，把邀请码发给学生吧。</div>
          <div v-else-if="!reminderRows.length" class="reminder-empty reminder-empty--done">🎉 全员已完成全部站点，没有需要提醒的成员。</div>
          <template v-else>
            <div v-for="member in reminderRows" :key="member.user_id" class="reminder-row">
              <div class="reminder-name">
                <strong>{{ member.nickname }}</strong>
                <el-tag size="small" :type="member.completed_spots === 0 ? 'danger' : 'warning'">{{ member.completed_spots }}/{{ detail.total_spots }} 站</el-tag>
              </div>
              <div class="reminder-spots">未打卡：{{ member.undone_names.join('、') }}</div>
            </div>
            <div class="reminder-actions">
              <el-button size="small" type="warning" plain @click="copyReminders">📋 复制提醒名单</el-button>
            </div>
          </template>
        </div>

        <div class="report-head">
          <h3>AI 小组研学报告</h3>
          <div>
            <el-button size="small" type="primary" :loading="reportLoading" @click="loadReport">✨ {{ taskReport ? '更新报告' : '生成报告' }}</el-button>
            <el-button v-if="taskReport" size="small" :loading="shareLoading" @click="shareReport">🔗 {{ shareInfo ? '刷新分享页' : '生成分享页' }}</el-button>
          </div>
        </div>
        <div v-if="!taskReport" class="report-empty">依据真实打卡进度生成小组亮点与下一步建议；AI 暂不可用时自动回退规则模板，报告始终可用。</div>
        <div v-else class="report-box">
          <div class="report-title">
            {{ taskReport.title }}
            <el-tag size="small" :type="taskReport.generated_by === 'ai' ? 'success' : 'info'">{{ taskReport.generated_by === 'ai' ? 'AI 生成' : '规则模板' }}</el-tag>
          </div>
          <p class="report-summary">{{ taskReport.summary }}</p>
          <div class="report-cols">
            <div>
              <h4>本次亮点</h4>
              <ul><li v-for="item in taskReport.highlights" :key="item">{{ item }}</li></ul>
            </div>
            <div>
              <h4>下一步建议</h4>
              <ol><li v-for="item in taskReport.suggestions" :key="item">{{ item }}</li></ol>
            </div>
          </div>
          <div v-if="taskReport.notice" class="form-hint">{{ taskReport.notice }}</div>
          <div v-if="shareInfo" class="share-box">
            <span>只读分享页：</span>
            <a :href="shareInfo.url" target="_blank" rel="noopener">{{ shareInfo.url }}</a>
            <el-button size="small" link type="primary" @click="copyShare">复制链接</el-button>
          </div>
        </div>
        <p class="detail-tip">说明：小组进度按「组内任一成员在该点位的盖章」计算；每位成员的个人完成只算自己的盖章。学情来自真实盖章记录，不额外落库。</p>
      </template>
    </el-drawer>
  </section>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  createTask,
  deleteTask,
  fetchSpots,
  fetchTask,
  fetchTaskAnalytics,
  fetchTasks,
  generateTaskReport,
  patchTaskStatus,
  shareTaskReport,
  updateTask
} from '../../api'

// 与客户端 config/routes.js 的主题路线同名（管理端不能直接 import 学生端源码）
let reloadSeq = 0
const TEMPLATE_KEY = 'haisi_admin_task_templates_v1'
const presetList = [
  { key: 'bridge', label: '海丝桥梁线', names: ['洛阳桥', '六胜塔', '江口码头', '石湖码头'] },
  { key: 'faith', label: '多元信仰线', names: ['开元寺', '清净寺', '天后宫', '真武庙'] },
  { key: 'town', label: '古城生活线', names: ['蟳埔民俗村', '九日山祈风石刻'] }
]

const rows = ref([])
const total = ref(0)
const loading = ref(false)
const query = reactive({ page: 1, page_size: 10, status: '', keyword: '' })
const spotOptions = ref([])
const busyId = ref('')

const createVisible = ref(false)
const creating = ref(false)
const editingId = ref(null)
const templatePick = ref('')
const savedTemplates = ref([])
const form = reactive({ title: '', group_name: '', template: 'bridge', spot_ids: [], deadline: '' })

const detailVisible = ref(false)
const detail = ref(null)
const detailLoading = ref(false)

const analytics = reactive({ overview: null, leaderboard: [], spot_stats: [] })
const taskReport = ref(null)
const reportLoading = ref(false)
const shareLoading = ref(false)
const shareInfo = ref(null)

const overviewView = computed(() => {
  if (analytics.overview) return analytics.overview
  return {
    total_tasks: total.value,
    active_tasks: rows.value.filter((item) => item.status === 1 && !item.overdue).length,
    overdue_tasks: rows.value.filter((item) => item.status === 1 && item.overdue).length,
    total_members: rows.value.reduce((sum, item) => sum + (item.members_count || 0), 0),
    active_members: rows.value.reduce((sum, item) => sum + (item.active_members || 0), 0),
    avg_progress: rows.value.length
      ? Math.round(
          rows.value.reduce((sum, item) => sum + (item.progress_percent || 0), 0) /
            rows.value.length
        )
      : 0
  }
})
const reminderRows = computed(() => {
  if (!detail.value) return []
  const names = new Map((detail.value.spots || []).map((spot) => [spot.id, spot.name]))
  return (detail.value.members || [])
    .map((member) => ({
      ...member,
      undone_names: (member.undone_spot_ids || [])
        .map((id) => names.get(id))
        .filter(Boolean)
    }))
    .filter((member) => member.undone_names.length > 0)
})
const templateHint = computed(() => {
  if (form.template === 'custom') return '自定义：下拉框里按点选先后确定访问顺序，已选 ' + form.spot_ids.length + ' 个点位。'
  const preset = presetList.find((item) => item.key === form.template)
  return preset ? `按「${preset.label}」顺序自动填充 ${form.spot_ids.length} 个点位（不存在的点位自动跳过）。` : ''
})

function statusText(task) {
  if (task.status !== 1) return '已结束'
  if (task.overdue) return '已逾期'
  return '进行中'
}

function progressColor(task) {
  if (task.status !== 1) return '#9ca3af'
  if (task.progress_percent >= 100) return '#1f7a6e'
  if (task.overdue) return '#d97706'
  return '#0b3c5d'
}

function routeText(row) {
  return (row.spots || []).map((spot, index) => `${index + 1}.${spot.name}`).join(' → ')
}

function defaultDeadline() {
  const date = new Date()
  date.setDate(date.getDate() + 7)
  const pad = (value) => String(value).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} 23:59:59`
}

async function loadSpotOptions() {
  try {
    const data = await fetchSpots({ page: 1, page_size: 100 })
    spotOptions.value = (data.list || []).map((item) => ({
      id: item.id,
      name: item.name,
      district: item.district,
      category: item.category
    }))
  } catch {
    // 错误提示由 request.js 统一弹出
  }
}

async function reload(page = query.page) {
  query.page = page
  const seq = ++reloadSeq
  loading.value = true
  try {
    const data = await fetchTasks({
      page: query.page,
      page_size: query.page_size,
      status: query.status === '' ? undefined : query.status,
      keyword: query.keyword || undefined
    })
    if (seq !== reloadSeq) return
    rows.value = data.list || []
    total.value = data.total || 0
  } catch {
    // 错误提示由 request 拦截器统一展示；保留上一页数据不闪空
  } finally {
    if (seq === reloadSeq) loading.value = false
  }
}

async function loadAnalytics() {
  try {
    const data = await fetchTaskAnalytics()
    analytics.overview = data.overview || null
    analytics.leaderboard = data.leaderboard || []
    analytics.spot_stats = data.spot_stats || []
  } catch {
    // 错误提示由 request 拦截器统一展示；保留上一次图表
  }
}

async function refreshAll() {
  await Promise.all([reload(query.page), loadAnalytics()])
}

function applyTemplate() {
  if (form.template === 'custom') return
  const preset = presetList.find((item) => item.key === form.template)
  if (!preset) return
  const byName = new Map(spotOptions.value.map((spot) => [spot.name, spot.id]))
  form.spot_ids = preset.names.map((name) => byName.get(name)).filter(Boolean)
}

function resetForm() {
  form.title = ''
  form.group_name = ''
  form.template = 'bridge'
  form.deadline = defaultDeadline()
  templatePick.value = ''
  applyTemplate()
}

async function openCreate() {
  if (!spotOptions.value.length) await loadSpotOptions()
  editingId.value = null
  resetForm()
  createVisible.value = true
}

function detectTemplate(spotIds) {
  const ids = (spotIds || []).map(Number)
  const byName = new Map(spotOptions.value.map((spot) => [spot.name, spot.id]))
  for (const preset of presetList) {
    const expected = preset.names.map((name) => byName.get(name)).filter(Boolean)
    if (expected.length === ids.length && expected.every((id, index) => id === ids[index])) {
      return preset.key
    }
  }
  return 'custom'
}

async function sourceTask(row) {
  if (Array.isArray(row.spot_ids) && row.spot_ids.length) return row
  try {
    return await fetchTask(row.id)
  } catch {
    return null
  }
}

async function openEdit(row) {
  if (!spotOptions.value.length) await loadSpotOptions()
  const source = await sourceTask(row)
  if (!source) return
  editingId.value = source.id
  templatePick.value = ''
  form.title = source.title || ''
  form.group_name = source.group_name || ''
  form.spot_ids = [...(source.spot_ids || [])]
  form.template = detectTemplate(form.spot_ids)
  form.deadline = source.deadline || ''
  createVisible.value = true
}

async function openCopy(row) {
  if (!spotOptions.value.length) await loadSpotOptions()
  const source = await sourceTask(row)
  if (!source) return
  editingId.value = null
  templatePick.value = ''
  form.title = `${source.title || '小组任务'}（副本）`.slice(0, 100)
  form.group_name = source.group_name || ''
  form.spot_ids = [...(source.spot_ids || [])]
  form.template = detectTemplate(form.spot_ids)
  form.deadline = defaultDeadline()
  createVisible.value = true
}

function loadSavedTemplates() {
  try {
    const parsed = JSON.parse(localStorage.getItem(TEMPLATE_KEY) || '[]')
    savedTemplates.value = Array.isArray(parsed)
      ? parsed.filter((item) => item && item.id && item.name).slice(0, 20)
      : []
  } catch {
    savedTemplates.value = []
  }
}

function persistSavedTemplates() {
  try {
    localStorage.setItem(TEMPLATE_KEY, JSON.stringify(savedTemplates.value))
  } catch {
    // 本地存储不可用时仅本次会话保留模板
  }
}

async function saveCurrentTemplate() {
  let name = ''
  try {
    const result = await ElMessageBox.prompt(
      '给当前表单起一个模板名（保存在当前浏览器，不保存邀请码）',
      '保存任务模板',
      {
        inputValue: (form.title || form.group_name || '').slice(0, 30),
        inputPlaceholder: '例如：海丝桥梁周末模板',
        inputPattern: /^.{1,30}$/,
        inputErrorMessage: '模板名需要 1–30 个字符',
        confirmButtonText: '保存',
        cancelButtonText: '取消'
      }
    )
    name = String(result.value || '').trim()
  } catch {
    return
  }
  if (!name) return
  const tpl = {
    id: `tpl-${Date.now()}`,
    name: name.slice(0, 30),
    title: form.title,
    group_name: form.group_name,
    template: form.template,
    spot_ids: [...form.spot_ids],
    deadline: form.deadline || ''
  }
  savedTemplates.value = [tpl, ...savedTemplates.value.filter((item) => item.name !== tpl.name)].slice(0, 20)
  persistSavedTemplates()
  templatePick.value = tpl.id
  ElMessage.success(`模板「${tpl.name}」已保存`)
}

function loadSavedTemplate(id) {
  const tpl = savedTemplates.value.find((item) => item.id === id)
  if (!tpl) return
  form.title = tpl.title || ''
  form.group_name = tpl.group_name || ''
  form.template = tpl.template || 'custom'
  if (form.template === 'custom') form.spot_ids = [...(tpl.spot_ids || [])]
  else applyTemplate()
  const deadline = tpl.deadline ? new Date(String(tpl.deadline).replace(' ', 'T')) : null
  form.deadline = deadline && deadline.getTime() > Date.now() ? tpl.deadline : defaultDeadline()
  ElMessage.info(`已载入模板「${tpl.name}」，可调整后发布`)
}

async function deleteSavedTemplate() {
  const tpl = savedTemplates.value.find((item) => item.id === templatePick.value)
  if (!tpl) return
  try {
    await ElMessageBox.confirm(`删除模板「${tpl.name}」？不影响已发布任务。`, '删除模板', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消'
    })
  } catch {
    return
  }
  savedTemplates.value = savedTemplates.value.filter((item) => item.id !== tpl.id)
  persistSavedTemplates()
  templatePick.value = ''
  ElMessage.success('模板已删除')
}

async function submitCreate() {
  if (creating.value) return
  const title = form.title.trim()
  const groupName = form.group_name.trim()
  if (!title) {
    ElMessage.warning('请填写任务标题')
    return
  }
  if (!groupName) {
    ElMessage.warning('请填写小组名称')
    return
  }
  if (!form.spot_ids.length) {
    ElMessage.warning('请至少选择一个点位')
    return
  }
  creating.value = true
  try {
    const payload = {
      title,
      group_name: groupName,
      spot_ids: [...form.spot_ids],
      deadline: form.deadline || null
    }
    if (editingId.value) {
      const updated = await updateTask(editingId.value, payload)
      ElMessage.success('任务已更新；邀请码、成员与状态保持不变')
      if (detail.value && detail.value.id === editingId.value) detail.value = updated
      createVisible.value = false
      await Promise.all([reload(query.page), loadAnalytics()])
    } else {
      const created = await createTask(payload)
      ElMessage.success({ message: `任务已发布，邀请码 ${created.join_code}（发给学生加入）`, duration: 6500 })
      createVisible.value = false
      await Promise.all([reload(1), loadAnalytics()])
    }
  } catch {
    // 失败原因由 request 拦截器提示，保留对话框便于修改后重试
  } finally {
    creating.value = false
  }
}

async function copyCode(row) {
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(row.join_code)
      ElMessage.success(`邀请码已复制：${row.join_code}`)
      return
    }
  } catch {
    // 剪贴板不可用就退回提示
  }
  ElMessage.info(`邀请码：${row.join_code}`)
}

async function openDetail(row) {
  detailLoading.value = true
  try {
    detail.value = await fetchTask(row.id)
    taskReport.value = null
    shareInfo.value = null
    detailVisible.value = true
  } catch {
    // 错误已由拦截器提示
  } finally {
    detailLoading.value = false
  }
}

async function refreshDetail() {
  if (!detail.value) return
  detailLoading.value = true
  try {
    detail.value = await fetchTask(detail.value.id)
    await Promise.all([reload(query.page), loadAnalytics()])
  } catch {
    // 错误已由拦截器提示
  } finally {
    detailLoading.value = false
  }
}

async function toggleStatus(row) {
  if (busyId.value !== '') return
  busyId.value = `s${row.id}`
  try {
    const next = row.status === 1 ? 0 : 1
    const updated = await patchTaskStatus(row.id, next)
    ElMessage.success(next === 0 ? '任务已结束（学生不能新加入）' : '任务已恢复进行中')
    if (detail.value && detail.value.id === row.id) detail.value = { ...detail.value, ...updated }
    await Promise.all([reload(query.page), loadAnalytics()])
  } catch {
    // 错误已由拦截器提示
  } finally {
    busyId.value = ''
  }
}

async function removeTask(row) {
  if (busyId.value !== '') return
  try {
    await ElMessageBox.confirm(
      `确定删除「${row.title}」？组员加入关系会一起删除，学生的盖章记录不受影响。`,
      '删除小组任务',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' }
    )
  } catch {
    return
  }
  busyId.value = `d${row.id}`
  try {
    await deleteTask(row.id)
    ElMessage.success('任务已删除')
    if (detail.value && detail.value.id === row.id) detailVisible.value = false
    await Promise.all([reload(query.page), loadAnalytics()])
  } catch {
    // 错误已由拦截器提示
  } finally {
    busyId.value = ''
  }
}

async function loadReport() {
  if (!detail.value || reportLoading.value) return
  reportLoading.value = true
  try {
    taskReport.value = await generateTaskReport(detail.value.id)
    shareInfo.value = null
    ElMessage.success(
      taskReport.value.generated_by === 'ai'
        ? 'AI 小组研学报告已生成'
        : '研学报告已生成（AI 暂不可用，已用规则模板）'
    )
  } catch {
    // 错误已由拦截器提示
  } finally {
    reportLoading.value = false
  }
}

async function shareReport() {
  if (!detail.value || !taskReport.value || shareLoading.value) return
  shareLoading.value = true
  try {
    const shared = await shareTaskReport(detail.value.id, taskReport.value)
    if (shared.report) taskReport.value = shared.report
    shareInfo.value = { url: shared.url, token: shared.token, refreshed: shared.refreshed }
    ElMessage.success(shared.refreshed ? '分享页已刷新，原链接仍可访问' : '只读分享页已生成')
  } catch {
    // 错误已由拦截器提示
  } finally {
    shareLoading.value = false
  }
}

async function copyText(text) {
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(text)
      return true
    }
  } catch {
    // 剪贴板权限被拒时尝试旧方式
  }
  try {
    const area = document.createElement('textarea')
    area.value = text
    area.style.position = 'fixed'
    area.style.opacity = '0'
    document.body.appendChild(area)
    area.select()
    const copied = document.execCommand('copy')
    document.body.removeChild(area)
    return copied
  } catch {
    return false
  }
}

async function copyShare() {
  if (!shareInfo.value) return
  if (await copyText(shareInfo.value.url)) ElMessage.success('分享链接已复制')
  else ElMessage.info(`分享链接：${shareInfo.value.url}`)
}

async function copyReminders() {
  if (!detail.value || !reminderRows.value.length) return
  const lines = [
    `【${detail.value.group_name}】「${detail.value.title}」研学任务打卡提醒`,
    `截止：${detail.value.deadline ? detail.value.deadline.slice(0, 16) : '不设'}`,
    ...reminderRows.value.map(
      (member) =>
        `@${member.nickname} 还未打卡：${member.undone_names.join('、')}（个人已点亮 ${member.completed_spots}/${detail.value.total_spots} 站）`
    ),
    '请尽快到点位附近完成「到站打卡」，点亮进度会实时同步到小组学情看板。'
  ]
  const text = lines.join('\n')
  if (await copyText(text)) ElMessage.success('提醒名单已复制，可直接粘贴到班级群')
  else ElMessage.warning('浏览器未允许自动复制，请手动选择名单文本')
}

onMounted(() => {
  // 点位选项与任务列表互不依赖：并行加载，看板不必等点位字典
  loadSavedTemplates()
  loadSpotOptions()
  reload(1)
  loadAnalytics()
})
</script>

<style scoped>
.page__head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 16px;
}
.page__head h1 {
  margin: 0 0 6px;
  font-size: 20px;
}
.page__head p {
  margin: 0;
  color: var(--color-muted);
  font-size: 13px;
  line-height: 1.6;
}
.overview {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
  margin-bottom: 14px;
}
.ov {
  padding: 14px 16px;
  border-radius: 12px;
  background: linear-gradient(135deg, #0b3c5d, #1f7a6e);
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.ov__label {
  color: #cfe3dc;
  font-size: 12px;
}
.ov__num {
  color: #f7f3ea;
  font-size: 25px;
  line-height: 1.1;
}
.ov__num small {
  font-size: 12px;
  font-weight: 400;
  color: #cfe3dc;
}
.card {
  padding: 14px;
  border-radius: 12px;
  background: #fff;
}
.toolbar {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 14px;
}
.task-title {
  color: #0b3c5d;
  font-weight: 700;
  line-height: 1.5;
}
.task-group {
  margin-top: 3px;
  color: #6b7280;
  font-size: 12px;
}
.route-text {
  color: #374151;
  font-size: 12px;
  line-height: 1.6;
}
.code {
  display: inline-block;
  padding: 3px 8px;
  border-radius: 6px;
  background: #eef4f1;
  color: #0b3c5d;
  font-weight: 700;
  letter-spacing: 0.08em;
  font-family: Consolas, monospace;
}
.progress-sub {
  margin-top: 4px;
  color: #6b7280;
  font-size: 11px;
}
.deadline {
  margin-top: 4px;
  color: #9ca3af;
  font-size: 11px;
}
.pager {
  margin-top: 14px;
  justify-content: flex-end;
}
.form-hint {
  margin-top: 4px;
  color: #9ca3af;
  font-size: 11px;
  line-height: 1.5;
}
.detail-top {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 10px;
}
.detail-label {
  margin-right: 6px;
  color: #9ca3af;
  font-size: 12px;
}
.detail-code {
  color: #0b3c5d;
  font-size: 20px;
  letter-spacing: 0.12em;
}
.detail-sub {
  margin-top: 8px;
  color: #4b5563;
  font-size: 12px;
  line-height: 1.6;
}
.detail-top h3,
.detail-sub h3 {
  margin: 0;
}
h3 {
  margin: 18px 0 8px;
  color: #0b3c5d;
  font-size: 14px;
}
.stop-row {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 10px 0;
  border-bottom: 1px solid #f1ece1;
}
.stop-no {
  flex-shrink: 0;
  width: 24px;
  height: 24px;
  line-height: 24px;
  text-align: center;
  border-radius: 50%;
  background: #ece7db;
  color: #6b7280;
  font-size: 12px;
  font-weight: 700;
}
.stop-no--done {
  background: #1f7a6e;
  color: #fff;
}
.stop-info {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 3px;
}
.stop-info strong {
  color: #0b3c5d;
  font-size: 13px;
}
.stop-info span {
  color: #9ca3af;
  font-size: 11px;
}
.stop-state {
  max-width: 270px;
  text-align: right;
}
.done-by {
  margin-top: 4px;
  color: #6b7280;
  font-size: 11px;
  line-height: 1.5;
  word-break: break-all;
}
.detail-tip {
  margin-top: 10px;
  color: #9ca3af;
  font-size: 11px;
  line-height: 1.6;
}
.insight-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
  margin-bottom: 14px;
}
.panel {
  padding: 14px 16px;
  border-radius: 12px;
  background: #fff;
  border: 1px solid #eef1ee;
}
.panel__head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 10px;
}
.panel__head h2 {
  margin: 0;
  font-size: 15px;
  color: #0b3c5d;
}
.panel__head span {
  font-size: 11px;
  color: #9ca3af;
}
.panel-empty {
  padding: 18px 0;
  color: #9ca3af;
  font-size: 12px;
}
.panel-scroll {
  max-height: 285px;
  overflow-y: auto;
  padding-right: 4px;
}
.rank-row {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 7px 0;
  border-bottom: 1px dashed #edf0ed;
}
.rank-row:last-child {
  border-bottom: 0;
}
.rank-no {
  flex: 0 0 23px;
  width: 23px;
  height: 23px;
  line-height: 23px;
  text-align: center;
  border-radius: 50%;
  background: #eef4f1;
  color: #5b6b68;
  font-size: 11px;
  font-weight: 700;
}
.rank-no--top {
  background: linear-gradient(135deg, #b89752, #e3bd72);
  color: #fff;
}
.rank-main {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.rank-main strong {
  font-size: 13px;
  color: #1f2937;
}
.rank-main small {
  color: #8b97a3;
  font-size: 11px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.rank-bar {
  flex: 0 0 118px;
  display: flex;
  align-items: center;
  gap: 7px;
}
.rank-bar span {
  flex: 0 0 34px;
  font-size: 12px;
  font-weight: 700;
  color: #0b3c5d;
  text-align: right;
}
.bar {
  flex: 1;
  height: 8px;
  border-radius: 999px;
  background: #edf2ef;
  overflow: hidden;
}
.bar i {
  display: block;
  height: 100%;
  border-radius: 999px;
  background: linear-gradient(90deg, #0b3c5d, #2b9a87);
}
.bar i.bar--low {
  background: linear-gradient(90deg, #c27a1a, #e0a44a);
}
.spot-stat-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 6px 0;
}
.spot-stat-name {
  flex: 0 0 138px;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 1px;
}
.spot-stat-name strong {
  font-size: 12.5px;
  color: #1f2937;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.spot-stat-name small {
  font-size: 10.5px;
  color: #8b97a3;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.bar--wide {
  flex: 1;
  min-width: 70px;
}
.rate-num {
  flex: 0 0 36px;
  text-align: right;
  font-size: 12px;
  font-weight: 700;
  color: #0b3c5d;
}
.tpl-row {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
}
.reminder-box {
  border: 1px solid #f1eadf;
  border-radius: 10px;
  background: #fffbf4;
  padding: 10px 12px;
}
.reminder-empty {
  color: #9ca3af;
  font-size: 12px;
  padding: 4px 0;
}
.reminder-empty--done {
  color: #1f7a6e;
}
.reminder-row {
  padding: 7px 0;
  border-bottom: 1px dashed #ede3d4;
}
.reminder-row:last-of-type {
  border-bottom: 0;
}
.reminder-name {
  display: flex;
  align-items: center;
  gap: 8px;
}
.reminder-name strong {
  color: #1f2937;
  font-size: 13px;
}
.reminder-spots {
  margin-top: 4px;
  color: #8b5e2a;
  font-size: 12px;
  line-height: 1.5;
  word-break: break-all;
}
.reminder-actions {
  margin-top: 6px;
  display: flex;
  justify-content: flex-end;
}
.report-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin: 18px 0 8px;
}
.report-head h3 {
  margin: 0;
}
.report-empty {
  border: 1px dashed #d8e0d8;
  border-radius: 10px;
  padding: 10px 12px;
  color: #8b97a3;
  font-size: 12px;
  line-height: 1.6;
  background: #fbfcfa;
}
.report-box {
  border: 1px solid #e7dfce;
  border-radius: 12px;
  padding: 12px 14px;
  background: linear-gradient(150deg, #fffdf8, #f7fbf7);
}
.report-title {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  color: #0b3c5d;
  font-weight: 700;
  font-size: 14px;
}
.report-summary {
  margin: 8px 0;
  color: #36454a;
  font-size: 13px;
  line-height: 1.75;
}
.report-cols {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}
.report-cols h4 {
  margin: 4px 0;
  font-size: 12px;
  color: #8a5a2a;
}
.report-cols ul,
.report-cols ol {
  margin: 0;
  padding-left: 18px;
  color: #56646a;
  font-size: 12px;
  line-height: 1.7;
}
.share-box {
  margin-top: 8px;
  padding-top: 8px;
  border-top: 1px dashed #e2d8c4;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 6px;
  font-size: 12px;
  color: #6b7280;
}
.share-box a {
  color: #0b3c5d;
  word-break: break-all;
}
@media (max-width: 1000px) {
  .overview {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .insight-grid {
    grid-template-columns: 1fr;
  }
}
</style>
