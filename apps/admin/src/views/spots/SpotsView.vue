<!--
  SpotsView.vue：教师端「点位管理」页。

  职责：分页列表 + 关键词/区县/上下架筛选；新增/编辑弹窗（含封面上传）；上下架切换；
  排序值编辑；删除（后端 409 时把四类计数摊开给学生看）。
  依赖：api/index.js 的 fetchSpots/createSpot/updateSpot/deleteSpot/patchSpotStatus/
  patchSpotSort/uploadImage；Element Plus 表单、表格、上传。
  被谁依赖：router 的 /spots 与 AdminLayout 菜单「点位管理」。
-->
<template>
  <section class="page">
    <header class="page__head">
      <div>
        <h1>点位管理</h1>
        <p>管理泉州世遗研学点位：新增、编辑、上下架、排序与删除。下架后学生端立即看不到。</p>
      </div>
      <el-button type="primary" :icon="Plus" @click="openCreate">新增点位</el-button>
    </header>

    <div class="toolbar">
      <el-input
        v-model="query.keyword"
        class="toolbar__input"
        placeholder="搜索名称 / 简介 / 地址"
        clearable
        :prefix-icon="Search"
        @keyup.enter="reload(1)"
        @clear="reload(1)"
      />
      <el-select v-model="query.district" class="toolbar__select" placeholder="全部区县" clearable @change="reload(1)">
        <el-option v-for="item in districts" :key="item" :label="item" :value="item" />
      </el-select>
      <el-select v-model="query.status" class="toolbar__select" placeholder="全部状态" clearable @change="reload(1)">
        <el-option label="已上架" :value="1" />
        <el-option label="已下架" :value="0" />
      </el-select>
      <el-button :disabled="loading" @click="reload(1)">查询</el-button>
    </div>

    <el-table v-loading="loading" :data="rows" border stripe class="table">
      <el-table-column prop="id" label="ID" width="70" align="center" />
      <el-table-column label="封面" width="90" align="center">
        <template #default="{ row }">
          <img v-if="row.image" :src="row.image" class="cover" alt="" />
          <span v-else class="muted">无</span>
        </template>
      </el-table-column>
      <el-table-column prop="name" label="名称" min-width="140" show-overflow-tooltip />
      <el-table-column prop="district" label="区县" width="100" />
      <el-table-column prop="category" label="分类" width="100" />
      <el-table-column prop="sort_order" label="排序" width="90" align="center" />
      <el-table-column label="状态" width="100" align="center">
        <template #default="{ row }">
          <el-tag :type="row.status === 1 ? 'success' : 'info'" size="small">
            {{ row.status === 1 ? '已上架' : '已下架' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="280" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" :disabled="rowBusy" @click="openEdit(row)">编辑</el-button>
          <el-button
            link
            type="primary"
            :loading="togglingId === row.id"
            :disabled="rowBusy"
            @click="toggleStatus(row)"
          >
            {{ row.status === 1 ? '下架' : '上架' }}
          </el-button>
          <el-button
            link
            type="primary"
            :loading="sortingId === row.id"
            :disabled="rowBusy"
            @click="editSort(row)"
          >排序</el-button>
          <el-button
            link
            type="danger"
            :loading="deletingId === row.id"
            :disabled="rowBusy"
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

    <el-dialog v-model="dialogVisible" :title="editing ? '编辑点位' : '新增点位'" width="720px" :close-on-click-modal="false">
      <el-form ref="formRef" :model="form" :rules="rules" label-width="92px">
        <el-form-item label="名称" prop="name">
          <el-input v-model="form.name" maxlength="100" show-word-limit placeholder="如：洛阳桥" />
        </el-form-item>
        <el-row :gutter="16">
          <el-col :span="12">
            <el-form-item label="区县" prop="district">
              <el-input v-model="form.district" maxlength="32" placeholder="如：洛江区" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="分类" prop="category">
              <el-input v-model="form.category" maxlength="32" placeholder="如：桥梁" />
            </el-form-item>
          </el-col>
        </el-row>
        <el-row :gutter="16">
          <el-col :span="12">
            <el-form-item label="经度" prop="lng">
              <el-input-number v-model="form.lng" :precision="6" :step="0.001" controls-position="right" class="full" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="纬度" prop="lat">
              <el-input-number v-model="form.lat" :precision="6" :step="0.001" controls-position="right" class="full" />
            </el-form-item>
          </el-col>
        </el-row>
        <el-form-item label="简介" prop="summary">
          <el-input v-model="form.summary" type="textarea" :rows="2" maxlength="500" show-word-limit />
        </el-form-item>
        <el-form-item label="详细介绍">
          <el-input v-model="form.description" type="textarea" :rows="4" />
        </el-form-item>
        <el-form-item label="地址">
          <el-input v-model="form.address" maxlength="255" />
        </el-form-item>
        <el-row :gutter="16">
          <el-col :span="12">
            <el-form-item label="开放时间">
              <el-input v-model="form.open_time" maxlength="120" placeholder="以景区公告为准" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="门票">
              <el-input v-model="form.ticket" maxlength="120" placeholder="以景区公告为准" />
            </el-form-item>
          </el-col>
        </el-row>
        <el-row :gutter="16">
          <el-col :span="8">
            <el-form-item label="排序值">
              <el-input-number v-model="form.sort_order" :step="10" controls-position="right" class="full" />
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="推荐">
              <el-switch v-model="form.is_recommend" :active-value="1" :inactive-value="0" />
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="上架">
              <el-switch v-model="form.status" :active-value="1" :inactive-value="0" />
            </el-form-item>
          </el-col>
        </el-row>
        <el-form-item label="封面图">
          <div class="upload-row">
            <img v-if="form.image" :src="form.image" class="cover cover--lg" alt="" />
            <el-upload :show-file-list="false" :before-upload="beforeUpload" :http-request="doUpload" accept="image/*">
              <el-button :loading="uploading" :disabled="uploading">选择图片</el-button>
            </el-upload>
            <span class="muted">png / jpg / webp，≤ 5 MB</span>
          </div>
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
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Search } from '@element-plus/icons-vue'
import {
  createSpot,
  deleteSpot,
  fetchSpots,
  patchSpotSort,
  patchSpotStatus,
  updateSpot,
  uploadImage
} from '../../api'

const districts = ['鲤城区', '丰泽区', '洛江区', '泉港区', '晋江市', '石狮市', '南安市', '惠安县', '安溪县', '永春县', '德化县']

const rows = ref([])
const total = ref(0)
const loading = ref(false)
const query = reactive({ page: 1, page_size: 10, keyword: '', district: '', status: '' })

const dialogVisible = ref(false)
const submitting = ref(false)
const uploading = ref(false)
// 行内操作防连点：同一时间只允许一个上下架/排序/删除请求在跑
const togglingId = ref(null)
const sortingId = ref(null)
const deletingId = ref(null)
const rowBusy = computed(
  () => togglingId.value !== null || sortingId.value !== null || deletingId.value !== null
)
const editing = ref(null)
const formRef = ref(null)
const form = reactive(emptyForm())

const rules = {
  name: [{ required: true, message: '请填写名称', trigger: 'blur' }],
  district: [{ required: true, message: '请填写区县', trigger: 'blur' }],
  category: [{ required: true, message: '请填写分类', trigger: 'blur' }],
  summary: [{ required: true, message: '请填写简介', trigger: 'blur' }],
  lng: [{ required: true, message: '请填写经度', trigger: 'blur' }],
  lat: [{ required: true, message: '请填写纬度', trigger: 'blur' }]
}

function emptyForm() {
  return {
    name: '',
    district: '',
    category: '',
    lng: 118.6,
    lat: 24.9,
    summary: '',
    description: '',
    address: '',
    open_time: '以景区公告为准',
    ticket: '以景区公告为准',
    image: '',
    status: 1,
    is_recommend: 0,
    sort_order: 100
  }
}

async function reload(page = query.page) {
  query.page = page
  loading.value = true
  try {
    const data = await fetchSpots({
      page: query.page,
      page_size: query.page_size,
      keyword: query.keyword || undefined,
      district: query.district || undefined,
      status: query.status === '' ? undefined : query.status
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
  dialogVisible.value = true
  formRef.value?.clearValidate()
}

function openEdit(row) {
  editing.value = row.id
  Object.assign(form, emptyForm(), row)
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
      await updateSpot(editing.value, { ...form })
      ElMessage.success('已保存')
    } else {
      await createSpot({ ...form })
      ElMessage.success('已新增')
    }
    dialogVisible.value = false
    await reload()
  } catch {
    // 409 重名等错误已由 request.js 统一提示
  } finally {
    submitting.value = false
  }
}

async function toggleStatus(row) {
  if (rowBusy.value) return
  togglingId.value = row.id
  const next = row.status === 1 ? 0 : 1
  try {
    await patchSpotStatus(row.id, next)
    ElMessage.success(next === 1 ? '已上架' : '已下架')
    await reload()
  } catch {
    // 失败提示已由 request.js 统一处理
  } finally {
    togglingId.value = null
  }
}

async function editSort(row) {
  if (rowBusy.value) return
  try {
    const { value } = await ElMessageBox.prompt('排序值越小越靠前，可为负数', `修改「${row.name}」排序`, {
      inputValue: String(row.sort_order),
      inputPattern: /^-?\d+$/,
      inputErrorMessage: '请输入整数'
    })
    sortingId.value = row.id
    await patchSpotSort(row.id, Number(value))
    ElMessage.success('排序已更新')
    await reload()
  } catch {
    // 取消或校验失败都不处理
  } finally {
    sortingId.value = null
  }
}

async function remove(row) {
  if (rowBusy.value) return
  try {
    await ElMessageBox.confirm(`确认删除「${row.name}」？有关联讲解词/收藏/打卡时后端会拒绝。`, '删除点位', {
      type: 'warning'
    })
  } catch {
    return
  }
  deletingId.value = row.id
  try {
    await deleteSpot(row.id)
    ElMessage.success('已删除')
    await reload()
  } catch (error) {
    // 409 的 data 里带着四类计数，摊开告诉老师到底卡在哪
    if (error.code === 409 && error.data) {
      const detail = [`讲解词 ${error.data.guides}`, `收藏 ${error.data.favorites}`, `打卡 ${error.data.checkins}`, `问答 ${error.data.chat_logs}`]
      ElMessageBox.alert(detail.join(' / '), '仍有关联数据，不能删除', { type: 'warning' })
    }
  } finally {
    deletingId.value = null
  }
}

function beforeUpload(file) {
  const okType = ['image/png', 'image/jpeg', 'image/webp', 'image/gif'].includes(file.type)
  const okSize = file.size <= 5 * 1024 * 1024
  if (!okType) ElMessage.error('只支持 png / jpg / webp / gif')
  if (!okSize) ElMessage.error('图片不能超过 5 MB')
  return okType && okSize
}

async function doUpload({ file }) {
  uploading.value = true
  try {
    const data = await uploadImage(file)
    form.image = data.url
    ElMessage.success('上传成功')
  } catch (error) {
    ElMessage.error(error.message || '上传失败')
  } finally {
    uploading.value = false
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
.table {
  width: 100%;
}
.cover {
  width: 52px;
  height: 36px;
  object-fit: cover;
  border-radius: 4px;
  border: 1px solid var(--color-border);
}
.cover--lg {
  width: 120px;
  height: 80px;
}
.upload-row {
  display: flex;
  align-items: center;
  gap: 12px;
}
.muted {
  color: var(--color-muted);
  font-size: 12px;
}
.pager {
  margin-top: 14px;
  justify-content: flex-end;
}
.full {
  width: 100%;
}
</style>
