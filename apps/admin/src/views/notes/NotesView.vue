<!-- views/notes/NotesView.vue：教师端观察笔记管理（设为优秀作品、教师点评） -->
<template>
  <section class="page">
    <header class="page__head">
      <div>
        <h1>研学观察笔记 · 作品墙管理</h1>
        <p>查看学生打卡时写下的现场观察，设为「优秀作品」置顶到学生作品墙，或用教师身份写一句点评。</p>
      </div>
      <el-button :loading="loading" @click="load">刷新</el-button>
    </header>
    <div class="toolbar">
      <el-input v-model="keyword" clearable placeholder="搜索昵称 / 点位 / 笔记内容" style="width: 300px" @keyup.enter="load(1)" @clear="load(1)" />
      <el-button type="primary" @click="load(1)">查询</el-button>
      <span class="tip">共 {{ total }} 篇观察笔记 · 优秀作品会在学生作品墙优先展示</span>
    </div>
    <el-table v-loading="loading" :data="rows" border stripe empty-text="还没有学生提交观察笔记">
      <el-table-column label="学生 / 点位" width="170">
        <template #default="{ row }">
          <strong>{{ row.nickname }}</strong>
          <div class="muted">{{ row.spot_name }}</div>
        </template>
      </el-table-column>
      <el-table-column label="观察笔记" min-width="300">
        <template #default="{ row }">
          <div class="note-text">{{ row.note }}</div>
          <el-image v-if="row.photo" :src="row.photo" :preview-src-list="[row.photo]" fit="cover" style="width: 70px; height: 70px; border-radius: 8px; margin-top: 6px" />
          <div v-if="row.featured" class="featured">⭐ 优秀作品 · {{ row.featured_by }} · {{ String(row.featured_time || '').slice(0, 16) }}</div>
        </template>
      </el-table-column>
      <el-table-column label="互动" width="100">
        <template #default="{ row }">
          <div>❤️ {{ row.like_count }}</div>
          <div class="muted">💬 {{ row.comment_count }}</div>
        </template>
      </el-table-column>
      <el-table-column label="时间" width="145">
        <template #default="{ row }">{{ row.checkin_time }}</template>
      </el-table-column>
      <el-table-column label="操作" width="180" fixed="right">
        <template #default="{ row }">
          <el-button link :type="row.featured ? 'warning' : 'success'" :loading="busyId === row.id" @click="toggleFeatured(row)">{{ row.featured ? '取消优秀' : '设为优秀' }}</el-button>
          <el-button link type="primary" @click="openComment(row)">教师点评</el-button>
        </template>
      </el-table-column>
    </el-table>
    <el-pagination class="pager" :current-page="page" :page-size="pageSize" :total="total" layout="total, prev, pager, next" @current-change="load" />

    <el-dialog v-model="commentVisible" title="教师点评" width="540px">
      <div class="quote">{{ currentNote?.note }}</div>
      <el-input v-model="commentText" type="textarea" :rows="3" maxlength="300" show-word-limit placeholder="写一句具体的鼓励或观察建议，会以「教师」身份展示在作品墙" />
      <div v-if="currentNote?.comments?.length" class="comment-list">
        <div v-for="(comment, index) in currentNote.comments" :key="index" class="comment-row"><b>{{ comment.author_name }}：</b>{{ comment.content }}</div>
      </div>
      <template #footer>
        <el-button @click="commentVisible = false">取消</el-button>
        <el-button type="primary" :loading="commenting" @click="submitComment">发布教师点评</el-button>
      </template>
    </el-dialog>
  </section>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { commentNoteAsTeacher, featureNote, fetchNotes } from '../../api'

const rows = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(10)
const keyword = ref('')
const loading = ref(false)
const busyId = ref(null)
const commentVisible = ref(false)
const currentNote = ref(null)
const commentText = ref('')
const commenting = ref(false)

async function load(targetPage = page.value) {
  page.value = typeof targetPage === 'number' ? targetPage : 1
  loading.value = true
  try {
    const data = await fetchNotes({ page: page.value, page_size: pageSize.value, keyword: keyword.value || undefined })
    rows.value = data.list || []
    total.value = data.total || 0
  } catch {
    // request 拦截器已提示
  } finally {
    loading.value = false
  }
}

async function toggleFeatured(row) {
  if (busyId.value) return
  busyId.value = row.id
  try {
    const result = await featureNote(row.id, !row.featured)
    row.featured = result.featured
    ElMessage.success(result.featured ? '已设为优秀作品，将优先展示在学生作品墙' : '已取消优秀作品标记')
    await load(page.value)
  } catch {
    // 拦截器已提示
  } finally {
    busyId.value = null
  }
}

function openComment(row) {
  currentNote.value = row
  commentText.value = ''
  commentVisible.value = true
}
async function submitComment() {
  const content = commentText.value.trim()
  if (!content) {
    ElMessage.warning('请先写点评内容')
    return
  }
  if (commenting.value || !currentNote.value) return
  commenting.value = true
  try {
    const comment = await commentNoteAsTeacher(currentNote.value.id, content)
    if (!currentNote.value.comments) currentNote.value.comments = []
    currentNote.value.comments.push(comment)
    currentNote.value.comment_count = currentNote.value.comments.length
    commentText.value = ''
    commentVisible.value = false
    ElMessage.success('教师点评已发布到作品墙')
    await load(page.value)
  } catch {
    // 拦截器已提示
  } finally {
    commenting.value = false
  }
}
onMounted(() => load(1))
</script>

<style scoped>
.page { padding: 20px; }
.page__head { display: flex; justify-content: space-between; gap: 16px; align-items: flex-start; margin-bottom: 14px; }
.page__head h1 { margin: 0 0 6px; font-size: 20px; }
.page__head p { margin: 0; color: var(--color-muted); font-size: 13px; line-height: 1.6; }
.toolbar { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin-bottom: 12px; }
.tip { color: #8a94a0; font-size: 12px; }
.muted { color: #8a94a0; font-size: 11.5px; margin-top: 2px; }
.note-text { color: #334155; font-size: 13px; line-height: 1.7; white-space: pre-wrap; }
.featured { display: inline-block; margin-top: 6px; padding: 2px 8px; border-radius: 999px; background: #fff3dd; color: #a16207; font-size: 11px; }
.pager { margin-top: 12px; justify-content: flex-end; }
.quote { margin-bottom: 10px; padding: 10px 12px; border-radius: 9px; background: #faf7f0; color: #4b5563; font-size: 13px; line-height: 1.7; }
.comment-list { margin-top: 10px; padding-top: 8px; border-top: 1px dashed #e6decf; max-height: 160px; overflow-y: auto; }
.comment-row { padding: 4px 0; font-size: 12px; line-height: 1.6; color: #52606a; }
</style>
