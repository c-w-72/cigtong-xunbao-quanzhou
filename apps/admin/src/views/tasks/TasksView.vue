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
        <p>把一条研学路线发布给一个小组，学生凭 6 位邀请码加入；组内任何一位成员盖章，这一站就点亮。</p>
      </div>
      <el-button type="primary" @click="openCreate">＋ 新建小组任务</el-button>
    </header>

    <div class="overview">
      <div class="ov">
        <span class="ov__label">任务总数</span>
        <strong class="ov__num">{{ total }}</strong>
      </div>
      <div class="ov">
        <span class="ov__label">本页进行中</span>
        <strong class="ov__num">{{ activeCount }}</strong>
      </div>
      <div class="ov">
        <span class="ov__label">本页小组参与</span>
        <strong class="ov__num">{{ totalMembers }} <small>人</small></strong>
      </div>
      <div class="ov">
        <span class="ov__label">本页平均完成度</span>
        <strong class="ov__num">{{ avgProgress }}<small>%</small></strong>
      </div>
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
        <el-button text :disabled="loading" @click="reload(query.page)">刷新学情</el-button>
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
        <el-table-column label="操作" width="190" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="openDetail(row)">学情</el-button>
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

    <el-dialog v-model="createVisible" title="新建小组研学任务" width="640px" :close-on-click-modal="false">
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
        <el-button type="primary" :loading="creating" :disabled="creating" @click="submitCreate">发布任务并生成邀请码</el-button>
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
        <p class="detail-tip">说明：小组进度按「组内任一成员在该点位的盖章」计算；每位成员的个人完成只算自己的盖章。学情来自真实盖章记录，不额外落库。</p>
      </template>
    </el-drawer>
  </section>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { createTask, deleteTask, fetchSpots, fetchTask, fetchTasks, patchTaskStatus } from '../../api'

// 与客户端 config/routes.js 的主题路线同名（管理端不能直接 import 学生端源码）
let reloadSeq = 0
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
const form = reactive({ title: '', group_name: '', template: 'bridge', spot_ids: [], deadline: '' })

const detailVisible = ref(false)
const detail = ref(null)
const detailLoading = ref(false)

const activeCount = computed(() => rows.value.filter((item) => item.status === 1 && !item.overdue).length)
const totalMembers = computed(() => rows.value.reduce((sum, item) => sum + (item.members_count || 0), 0))
const avgProgress = computed(() => {
  if (!rows.value.length) return 0
  return Math.round(rows.value.reduce((sum, item) => sum + (item.progress_percent || 0), 0) / rows.value.length)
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
  applyTemplate()
}

async function openCreate() {
  if (!spotOptions.value.length) await loadSpotOptions()
  resetForm()
  createVisible.value = true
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
    const created = await createTask({
      title,
      group_name: groupName,
      spot_ids: [...form.spot_ids],
      deadline: form.deadline || null
    })
    ElMessage.success({ message: `任务已发布，邀请码 ${created.join_code}（发给学生加入）`, duration: 6500 })
    createVisible.value = false
    await reload(1)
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
    await reload(query.page)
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
    await reload(query.page)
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
    await reload(query.page)
  } catch {
    // 错误已由拦截器提示
  } finally {
    busyId.value = ''
  }
}

onMounted(() => {
  // 点位选项与任务列表互不依赖：并行加载，看板不必等点位字典
  loadSpotOptions()
  reload(1)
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
</style>
