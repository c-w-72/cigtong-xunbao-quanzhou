<!--
  AiLogsView.vue：教师端「AI 记录」页。

  职责：分页查看学生与 AI 小导游的问答记录；按景点、差评、关键词筛选；
  点开详情看完整答案与 error_msg；可标/取消差评，作为提示词迭代依据。
  依赖：api/index.js 的 fetchAiLogs/fetchAiLog/markAiLogBad。
  被谁依赖：router 的 /ai-logs 与 AdminLayout 菜单「AI 记录」。
-->
<template>
  <section class="page">
    <header class="page__head">
      <div>
        <h1>AI 记录</h1>
        <p>每条提问都会落库：模型、耗时结果与错误摘要都可追溯。标差评用来筛出需要改提示词的样本。</p>
      </div>
    </header>

    <div class="toolbar">
      <el-select v-model="query.spot_id" class="toolbar__select" placeholder="全部点位" clearable filterable @change="reload(1)">
        <el-option v-for="spot in spotOptions" :key="spot.id" :label="spot.name" :value="spot.id" />
      </el-select>
      <el-select v-model="query.is_bad" class="toolbar__select" placeholder="全部评价" clearable @change="reload(1)">
        <el-option label="仅差评" :value="1" />
        <el-option label="正常" :value="0" />
      </el-select>
      <el-input
        v-model="query.keyword"
        class="toolbar__input"
        placeholder="搜索问题 / 回答"
        clearable
        :prefix-icon="Search"
        @keyup.enter="reload(1)"
        @clear="reload(1)"
      />
      <el-button :disabled="loading" @click="reload(1)">查询</el-button>
    </div>

    <el-table v-loading="loading" :data="rows" border stripe>
      <el-table-column prop="id" label="ID" width="60" align="center" />
      <el-table-column prop="device_id" label="设备号（脱敏）" width="140" />
      <el-table-column prop="spot_name" label="点位" width="110" show-overflow-tooltip>
        <template #default="{ row }">{{ row.spot_name || '（未绑定）' }}</template>
      </el-table-column>
      <el-table-column prop="question" label="问题" min-width="170" show-overflow-tooltip />
      <el-table-column prop="answer_preview" label="回答预览" min-width="190" show-overflow-tooltip />
      <el-table-column label="状态" width="90" align="center">
        <template #default="{ row }">
          <el-tag v-if="row.has_error" type="warning" size="small">上游异常</el-tag>
          <el-tag v-else-if="row.is_bad" type="danger" size="small">已差评</el-tag>
          <el-tag v-else type="success" size="small">正常</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="create_time" label="时间" width="170" />
      <el-table-column label="操作" width="140" fixed="right">
        <template #default="{ row }">
          <el-button
            link
            type="primary"
            :loading="openingId === row.id"
            :disabled="openingId !== null || badBusyId !== null"
            @click="openDetail(row)"
          >详情</el-button>
          <el-button
            link
            :type="row.is_bad ? 'success' : 'danger'"
            :loading="badBusyId === row.id"
            :disabled="openingId !== null || badBusyId !== null"
            @click="toggleBad(row)"
          >
            {{ row.is_bad ? '取消差评' : '标差评' }}
          </el-button>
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

    <el-dialog v-model="detailVisible" title="问答详情" width="720px">
      <el-descriptions v-if="detail" :column="2" border size="small">
        <el-descriptions-item label="记录 ID">{{ detail.id }}</el-descriptions-item>
        <el-descriptions-item label="设备号">{{ detail.device_id }}</el-descriptions-item>
        <el-descriptions-item label="点位">{{ detail.spot_name || '（未绑定）' }}</el-descriptions-item>
        <el-descriptions-item label="时间">{{ detail.create_time }}</el-descriptions-item>
        <el-descriptions-item label="provider">{{ detail.provider }}</el-descriptions-item>
        <el-descriptions-item label="model">{{ detail.model }}</el-descriptions-item>
        <el-descriptions-item label="错误摘要" :span="2">
          <span :class="{ danger: detail.error_msg }">{{ detail.error_msg || '无' }}</span>
        </el-descriptions-item>
      </el-descriptions>
      <div v-if="detail" class="qa">
        <h3>提问</h3>
        <p>{{ detail.question }}</p>
        <h3>回答</h3>
        <p class="qa__answer">{{ detail.answer || '（模型未返回内容）' }}</p>
      </div>
      <template #footer>
        <el-button
          :type="detail?.is_bad ? 'success' : 'danger'"
          plain
          :loading="detailBusy"
          :disabled="detailBusy"
          @click="markFromDetail(!detail?.is_bad)"
        >{{ detail?.is_bad ? '取消差评' : '标差评' }}</el-button>
        <el-button @click="detailVisible = false">关闭</el-button>
      </template>
    </el-dialog>
  </section>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Search } from '@element-plus/icons-vue'
import { fetchAiLog, fetchAiLogs, fetchSpots, markAiLogBad } from '../../api'

const rows = ref([])
const total = ref(0)
const loading = ref(false)
const spotOptions = ref([])
const query = reactive({ page: 1, page_size: 10, spot_id: '', is_bad: '', keyword: '' })

const detailVisible = ref(false)
const detail = ref(null)
const openingId = ref(null)
const badBusyId = ref(null)
const detailBusy = ref(false)

async function loadSpotOptions() {
  const data = await fetchSpots({ page: 1, page_size: 100 })
  spotOptions.value = data.list.map((item) => ({ id: item.id, name: item.name }))
}

async function reload(page = query.page) {
  query.page = page
  loading.value = true
  try {
    const data = await fetchAiLogs({
      page: query.page,
      page_size: query.page_size,
      spot_id: query.spot_id || undefined,
      is_bad: query.is_bad === '' ? undefined : query.is_bad,
      keyword: query.keyword || undefined
    })
    rows.value = data.list
    total.value = data.total
  } finally {
    loading.value = false
  }
}

async function openDetail(row) {
  if (openingId.value !== null || badBusyId.value !== null) return
  openingId.value = row.id
  try {
    detail.value = await fetchAiLog(row.id)
    detailVisible.value = true
  } catch {
    // 失败提示已由 request.js 统一处理
  } finally {
    openingId.value = null
  }
}

async function toggleBad(row) {
  if (openingId.value !== null || badBusyId.value !== null) return
  const next = !row.is_bad
  badBusyId.value = row.id
  try {
    await markAiLogBad(row.id, next)
    row.is_bad = next ? 1 : 0
    ElMessage.success(next ? '已标差评' : '已取消差评')
    if (query.is_bad !== '') await reload()
  } catch {
    // 失败提示已由 request.js 统一处理
  } finally {
    badBusyId.value = null
  }
}

async function markFromDetail(isBad) {
  if (detailBusy.value || !detail.value) return
  detailBusy.value = true
  try {
    await markAiLogBad(detail.value.id, isBad)
    detail.value.is_bad = isBad ? 1 : 0
    ElMessage.success(isBad ? '已标差评' : '已取消差评')
    detailVisible.value = false
    await reload()
  } catch {
    // 失败提示已由 request.js 统一处理
  } finally {
    detailBusy.value = false
  }
}

onMounted(async () => {
  await loadSpotOptions()
  await reload(1)
})
</script>

<style scoped>
.page__head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 18px;
}
.page__head h1 {
  margin: 0 0 6px;
  font-size: 20px;
}
.page__head p {
  margin: 0;
  color: var(--color-muted);
  font-size: 13px;
}
.toolbar {
  display: flex;
  gap: 10px;
  margin-bottom: 14px;
  flex-wrap: wrap;
}
.toolbar__input {
  width: 240px;
}
.toolbar__select {
  width: 180px;
}
.pager {
  margin-top: 14px;
  justify-content: flex-end;
}
.qa {
  margin-top: 16px;
}
.qa h3 {
  margin: 12px 0 4px;
  font-size: 13px;
  color: var(--color-muted);
  font-weight: 600;
}
.qa p {
  margin: 0;
  font-size: 14px;
  line-height: 1.7;
  white-space: pre-wrap;
}
.qa__answer {
  padding: 10px 12px;
  border-radius: var(--radius-sm);
  background: var(--color-fill, #f7f8fa);
}
.danger {
  color: #c0392b;
}
</style>
