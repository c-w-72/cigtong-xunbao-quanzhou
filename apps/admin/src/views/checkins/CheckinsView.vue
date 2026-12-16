<!--
  CheckinsView.vue：教师端「盖章记录」页。

  职责：按景点/关键词/日期区间筛选盖章记录；分页展示；一键导出与当前筛选一致的 CSV。
  依赖：api/index.js 的 fetchCheckins/exportCheckins、utils/request 的 downloadResponse。
  被谁依赖：router 的 /checkins 与 AdminLayout 菜单「盖章记录」。

  导出说明：响应是 blob，走 downloadResponse 落盘；文件名由后端 Content-Disposition 提供。
-->
<template>
  <section class="page">
    <header class="page__head">
      <div>
        <h1>盖章记录</h1>
        <p>学生到点位 500 米内才能盖章，距离由后端重算。导出 CSV 带 BOM，Excel 打开中文不乱码。</p>
      </div>
      <el-button type="primary" :icon="Download" :loading="exporting" :disabled="exporting" @click="doExport">导出 CSV</el-button>
    </header>

    <div class="toolbar">
      <el-select v-model="query.spot_id" class="toolbar__select" placeholder="全部点位" clearable filterable @change="reload(1)">
        <el-option v-for="spot in spotOptions" :key="spot.id" :label="spot.name" :value="spot.id" />
      </el-select>
      <el-input
        v-model="query.keyword"
        class="toolbar__input"
        placeholder="搜索景点 / 学生昵称"
        clearable
        :prefix-icon="Search"
        @keyup.enter="reload(1)"
        @clear="reload(1)"
      />
      <el-date-picker
        v-model="dateRange"
        type="daterange"
        unlink-panels
        range-separator="至"
        start-placeholder="开始日期"
        end-placeholder="结束日期"
        value-format="YYYY-MM-DD"
        @change="reload(1)"
      />
      <el-button :disabled="loading" @click="reload(1)">查询</el-button>
    </div>

    <el-table v-loading="loading" :data="rows" border stripe>
      <el-table-column prop="id" label="ID" width="70" align="center" />
      <el-table-column prop="nickname" label="学生" width="130" show-overflow-tooltip />
      <el-table-column prop="device_id" label="设备号（脱敏）" width="150" />
      <el-table-column prop="spot_name" label="点位" min-width="140" show-overflow-tooltip />
      <el-table-column label="距离 / 半径" width="130" align="center">
        <template #default="{ row }">{{ row.distance_m }} / {{ row.radius_m }} m</template>
      </el-table-column>
      <el-table-column label="坐标" width="170">
        <template #default="{ row }">{{ row.lat }}, {{ row.lng }}</template>
      </el-table-column>
      <el-table-column prop="checkin_time" label="盖章时间" width="170" />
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
  </section>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Download, Search } from '@element-plus/icons-vue'
import { exportCheckins, fetchCheckins, fetchSpots } from '../../api'
import { downloadResponse } from '../../utils/request'

const rows = ref([])
const total = ref(0)
const loading = ref(false)
const exporting = ref(false)
const spotOptions = ref([])
const dateRange = ref([])
const query = reactive({ page: 1, page_size: 10, spot_id: '', keyword: '' })

const filters = computed(() => ({
  spot_id: query.spot_id || undefined,
  keyword: query.keyword || undefined,
  start: dateRange.value?.[0] || undefined,
  end: dateRange.value?.[1] || undefined
}))

async function loadSpotOptions() {
  const data = await fetchSpots({ page: 1, page_size: 100 })
  spotOptions.value = data.list.map((item) => ({ id: item.id, name: item.name }))
}

async function reload(page = query.page) {
  query.page = page
  loading.value = true
  try {
    const data = await fetchCheckins({ page: query.page, page_size: query.page_size, ...filters.value })
    rows.value = data.list
    total.value = data.total
  } finally {
    loading.value = false
  }
}

async function doExport() {
  if (exporting.value) return
  exporting.value = true
  try {
    const response = await exportCheckins(filters.value)
    const filename = downloadResponse(response, 'checkins.csv')
    const count = response.headers?.['x-row-count'] || ''
    ElMessage.success(`已导出 ${filename}${count ? `（${count} 条）` : ''}`)
  } catch {
    // 失败提示已由 request.js / 拦截器统一处理
  } finally {
    exporting.value = false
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
  width: 200px;
}
.pager {
  margin-top: 14px;
  justify-content: flex-end;
}
</style>
