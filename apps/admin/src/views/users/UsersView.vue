<!--
  UsersView.vue：教师端「学生管理」页。

  职责：分页展示设备用户（device_id 已脱敏）、昵称、收藏/打卡数、注册与最近活跃时间；
  支持关键词与状态筛选；可停用/启用账号。
  依赖：api/index.js 的 fetchUsers/patchUserStatus。
  被谁依赖：router 的 /users 与 AdminLayout 菜单「学生管理」。

  说明：学生端用设备号识别身份，没有账号密码；停用只拦写操作，读接口仍放行。
-->
<template>
  <section class="page">
    <header class="page__head">
      <div>
        <h1>学生管理</h1>
        <p>学生首次打开小程序会自动建档，devid 已脱敏显示。停用后该设备只能浏览，不能收藏、盖章或提问。</p>
      </div>
    </header>

    <div class="toolbar">
      <el-input
        v-model="query.keyword"
        class="toolbar__input"
        placeholder="搜索昵称 / 设备号"
        clearable
        :prefix-icon="Search"
        @keyup.enter="reload(1)"
        @clear="reload(1)"
      />
      <el-select v-model="query.status" class="toolbar__select" placeholder="全部状态" clearable @change="reload(1)">
        <el-option label="正常" :value="1" />
        <el-option label="已停用" :value="0" />
      </el-select>
      <el-button :disabled="loading" @click="reload(1)">查询</el-button>
    </div>

    <el-table v-loading="loading" :data="rows" border stripe>
      <el-table-column prop="id" label="ID" width="70" align="center" />
      <el-table-column prop="device_id" label="设备号（脱敏）" width="160" />
      <el-table-column prop="nickname" label="昵称" min-width="140" show-overflow-tooltip />
      <el-table-column prop="favorite_count" label="收藏" width="80" align="center" />
      <el-table-column prop="checkin_count" label="盖章" width="80" align="center" />
      <el-table-column prop="create_time" label="注册时间" width="170" />
      <el-table-column prop="last_active_time" label="最近活跃" width="170" />
      <el-table-column label="状态" width="100" align="center">
        <template #default="{ row }">
          <el-tag :type="row.status === 1 ? 'success' : 'danger'" size="small">
            {{ row.status === 1 ? '正常' : '已停用' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="120" fixed="right">
        <template #default="{ row }">
          <el-button
            link
            :type="row.status === 1 ? 'danger' : 'primary'"
            :loading="togglingId === row.id"
            :disabled="togglingId !== null"
            @click="toggle(row)"
          >
            {{ row.status === 1 ? '停用' : '启用' }}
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
  </section>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Search } from '@element-plus/icons-vue'
import { fetchUsers, patchUserStatus } from '../../api'

const rows = ref([])
const total = ref(0)
const loading = ref(false)
const togglingId = ref(null)
const query = reactive({ page: 1, page_size: 10, keyword: '', status: '' })

async function reload(page = query.page) {
  query.page = page
  loading.value = true
  try {
    const data = await fetchUsers({
      page: query.page,
      page_size: query.page_size,
      keyword: query.keyword || undefined,
      status: query.status === '' ? undefined : query.status
    })
    rows.value = data.list
    total.value = data.total
  } finally {
    loading.value = false
  }
}

async function toggle(row) {
  if (togglingId.value !== null) return
  const next = row.status === 1 ? 0 : 1
  if (next === 0) {
    try {
      await ElMessageBox.confirm(
        `停用后「${row.nickname}」将不能收藏、盖章与提问，确定吗？`,
        '停用账号',
        { type: 'warning' }
      )
    } catch {
      return
    }
  }
  togglingId.value = row.id
  try {
    await patchUserStatus(row.id, next)
    ElMessage.success(next === 1 ? '已启用' : '已停用')
    await reload()
  } catch {
    // 失败提示已由 request.js 统一处理
  } finally {
    togglingId.value = null
  }
}

onMounted(() => reload(1))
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
  width: 260px;
}
.toolbar__select {
  width: 150px;
}
.pager {
  margin-top: 14px;
  justify-content: flex-end;
}
</style>
