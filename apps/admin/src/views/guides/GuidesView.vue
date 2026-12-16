<!--
  GuidesView.vue：教师端「讲解词管理」页。

  职责：按点位/关键词筛选讲解词分页；新增/编辑/删除；列表直接显示所属点位名。
  依赖：api/index.js 的 fetchGuides/createGuide/updateGuide/deleteGuide 与 fetchSpots（下拉选项）。
  被谁依赖：router 的 /guides 与 AdminLayout 菜单「讲解词」。
-->
<template>
  <section class="page">
    <header class="page__head">
      <div>
        <h1>讲解词管理</h1>
        <p>一条讲解词挂在一个点位下，按 sort_order 顺序展示；学生端点位详情与 AI 小导游都会用到。</p>
      </div>
      <el-button type="primary" :icon="Plus" @click="openCreate">新增讲解词</el-button>
    </header>

    <div class="toolbar">
      <el-select v-model="query.spot_id" class="toolbar__select" placeholder="全部点位" clearable filterable @change="reload(1)">
        <el-option v-for="spot in spotOptions" :key="spot.id" :label="spot.name" :value="spot.id" />
      </el-select>
      <el-input
        v-model="query.keyword"
        class="toolbar__input"
        placeholder="搜索标题 / 正文"
        clearable
        :prefix-icon="Search"
        @keyup.enter="reload(1)"
        @clear="reload(1)"
      />
      <el-button :disabled="loading" @click="reload(1)">查询</el-button>
    </div>

    <el-table v-loading="loading" :data="rows" border stripe>
      <el-table-column prop="id" label="ID" width="70" align="center" />
      <el-table-column prop="spot_name" label="所属点位" width="150" show-overflow-tooltip />
      <el-table-column prop="title" label="标题" min-width="180" show-overflow-tooltip />
      <el-table-column prop="content" label="正文" min-width="260" show-overflow-tooltip />
      <el-table-column prop="source" label="来源" width="180" show-overflow-tooltip />
      <el-table-column prop="sort_order" label="排序" width="80" align="center" />
      <el-table-column label="操作" width="140" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" :disabled="deletingId !== null" @click="openEdit(row)">编辑</el-button>
          <el-button
            link
            type="danger"
            :loading="deletingId === row.id"
            :disabled="deletingId !== null"
            @click="remove(row)"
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

    <el-dialog v-model="dialogVisible" :title="editing ? '编辑讲解词' : '新增讲解词'" width="680px" :close-on-click-modal="false">
      <el-form ref="formRef" :model="form" :rules="rules" label-width="92px">
        <el-form-item label="所属点位" prop="spot_id">
          <el-select v-model="form.spot_id" filterable placeholder="选择点位" class="full">
            <el-option v-for="spot in spotOptions" :key="spot.id" :label="spot.name" :value="spot.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="标题" prop="title">
          <el-input v-model="form.title" maxlength="150" show-word-limit placeholder="如：洛阳桥的建造" />
        </el-form-item>
        <el-form-item label="正文" prop="content">
          <el-input v-model="form.content" type="textarea" :rows="8" placeholder="2—4 句，讲清一个事实 + 一个可观察点" />
        </el-form-item>
        <el-form-item label="来源">
          <el-input v-model="form.source" maxlength="255" placeholder="如：泉州海外交通史博物馆公开资料" />
        </el-form-item>
        <el-form-item label="排序值">
          <el-input-number v-model="form.sort_order" :step="10" controls-position="right" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button :disabled="submitting" @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" :disabled="submitting" @click="submit">保存</el-button>
      </template>
    </el-dialog>
  </section>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Search } from '@element-plus/icons-vue'
import { createGuide, deleteGuide, fetchGuides, fetchSpots, updateGuide } from '../../api'

const rows = ref([])
const total = ref(0)
const loading = ref(false)
const spotOptions = ref([])
const query = reactive({ page: 1, page_size: 10, spot_id: '', keyword: '' })

const dialogVisible = ref(false)
const submitting = ref(false)
const deletingId = ref(null)
const editing = ref(null)
const formRef = ref(null)
const form = reactive(emptyForm())

const rules = {
  spot_id: [{ required: true, message: '请选择点位', trigger: 'change' }],
  title: [{ required: true, message: '请填写标题', trigger: 'blur' }],
  content: [{ required: true, message: '请填写正文', trigger: 'blur' }]
}

function emptyForm() {
  return { spot_id: null, title: '', content: '', source: '', sort_order: 10 }
}

async function loadSpotOptions() {
  const data = await fetchSpots({ page: 1, page_size: 100 })
  spotOptions.value = data.list.map((item) => ({ id: item.id, name: item.name }))
}

async function reload(page = query.page) {
  query.page = page
  loading.value = true
  try {
    const data = await fetchGuides({
      page: query.page,
      page_size: query.page_size,
      spot_id: query.spot_id || undefined,
      keyword: query.keyword || undefined
    })
    rows.value = data.list
    total.value = data.total
  } finally {
    loading.value = false
  }
}

function openCreate() {
  editing.value = null
  Object.assign(form, emptyForm())
  if (query.spot_id) form.spot_id = query.spot_id
  dialogVisible.value = true
  formRef.value?.clearValidate()
}

function openEdit(row) {
  editing.value = row.id
  Object.assign(form, emptyForm(), {
    spot_id: row.spot_id,
    title: row.title,
    content: row.content,
    source: row.source,
    sort_order: row.sort_order
  })
  dialogVisible.value = true
  formRef.value?.clearValidate()
}

async function submit() {
  try {
    await formRef.value.validate()
  } catch {
    return
  }
  submitting.value = true
  try {
    if (editing.value) {
      await updateGuide(editing.value, { ...form })
      ElMessage.success('已保存')
    } else {
      await createGuide({ ...form })
      ElMessage.success('已新增')
    }
    dialogVisible.value = false
    await reload()
  } catch {
    // 404/400 由 request.js 统一提示
  } finally {
    submitting.value = false
  }
}

async function remove(row) {
  if (deletingId.value !== null) return
  try {
    await ElMessageBox.confirm(`确认删除「${row.title}」？`, '删除讲解词', { type: 'warning' })
  } catch {
    return
  }
  deletingId.value = row.id
  try {
    await deleteGuide(row.id)
    ElMessage.success('已删除')
    await reload()
  } catch {
    // 失败提示已由 request.js 统一处理
  } finally {
    deletingId.value = null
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
  width: 260px;
}
.toolbar__select {
  width: 200px;
}
.pager {
  margin-top: 14px;
  justify-content: flex-end;
}
.full {
  width: 100%;
}
</style>
