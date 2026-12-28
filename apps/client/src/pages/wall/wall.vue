<!-- pages/wall/wall.vue：观察笔记作品墙（v1.8）——点赞、互评、教师点评、优秀作品优先 -->
<template>
  <view class="page">
    <view class="hero">
      <text class="hero__eyebrow">🖼 研学观察笔记 · 作品墙</text>
      <text class="hero__title">写下你在现场真正看到的东西</text>
      <text class="hero__sub">教师推荐与同学的观察笔记都在这里。给有启发的笔记点赞或留言；教师点评会以「教师」身份展示。</text>
    </view>
    <view class="filter-row">
      <view class="filter" :class="{ 'filter--on': onlyFeatured }" @click="toggleFeatured">⭐ 只看优秀作品</view>
      <text class="count">共 {{ total }} 篇</text>
    </view>
    <view v-if="state === 'loading'" class="tip">正在加载作品墙…</view>
    <view v-else-if="state === 'error'" class="tip tip--error"><text>{{ errorText }}</text><text class="retry" @click="load">重试</text></view>
    <view v-else-if="!shown.length" class="tip">还没有观察笔记。到打卡页写下一句现场观察，就会出现在这里。</view>
    <view v-else class="cards">
      <view v-for="note in shown" :key="note.id" class="card" :class="{ 'card--featured': note.featured }">
        <view class="card__head">
          <view class="card__who"><text class="card__name">{{ note.nickname }}</text><text class="card__meta">{{ note.spot_name }} · {{ (note.checkin_time || '').slice(5, 16) }}</text></view>
          <text v-if="note.featured" class="featured-tag">⭐ 教师推荐</text>
        </view>
        <text class="card__note">{{ note.note }}</text>
        <image v-if="note.photo" class="card__photo" :src="note.photo" mode="aspectFill" />
        <view class="card__actions">
          <text class="like-btn" :class="{ 'like-btn--on': note.liked_by_me }" @click="toggleLike(note)">{{ note.liked_by_me ? '❤️ 已赞' : '🤍 点赞' }} {{ note.like_count || 0 }}</text>
          <text class="comment-toggle" @click="openComment(note)">💬 评论 {{ note.comment_count || 0 }}</text>
        </view>
        <view v-if="note.comments && note.comments.length" class="comments">
          <view v-for="(comment, ci) in note.comments" :key="ci" class="comment" :class="{ 'comment--teacher': comment.author_type === 'teacher' }">
            <text class="comment__who">{{ comment.author_name }}{{ comment.author_type === 'teacher' ? ' · 教师' : '' }}：</text>
            <text class="comment__content">{{ comment.content }}</text>
          </view>
        </view>
        <view v-if="commentingId === note.id" class="comment-form">
          <input v-model="commentText" class="comment-input" maxlength="300" placeholder="写下你的观察或回应（最多 300 字）" />
          <view class="comment-submit" @click="submitComment(note)">{{ submitting ? '发送中…' : '发送' }}</view>
        </view>
      </view>
    </view>
  </view>
</template>

<script setup>
import { computed, ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import { commentNote, fetchNotesWall, likeNote, unlikeNote } from '../../api/index.js'

const state = ref('loading')
const errorText = ref('')
const notes = ref([])
const total = ref(0)
const onlyFeatured = ref(false)
const commentingId = ref(null)
const commentText = ref('')
const submitting = ref(false)
const shown = computed(() => (onlyFeatured.value ? notes.value.filter((item) => item.featured) : notes.value))

async function load() {
  state.value = 'loading'
  errorText.value = ''
  try {
    const data = await fetchNotesWall({ page: 1, page_size: 50 }, { showError: false })
    notes.value = data.list || []
    total.value = data.total || notes.value.length
    state.value = 'ok'
  } catch (error) {
    state.value = 'error'
    errorText.value = error?.message || '作品墙加载失败'
  }
}
function toggleFeatured() {
  onlyFeatured.value = !onlyFeatured.value
}
async function toggleLike(note) {
  try {
    const data = note.liked_by_me ? await unlikeNote(note.id) : await likeNote(note.id)
    note.liked_by_me = data.liked
    note.like_count = data.like_count
  } catch {
    // 拦截器已提示
  }
}
function openComment(note) {
  commentingId.value = commentingId.value === note.id ? null : note.id
  commentText.value = ''
}
async function submitComment(note) {
  const content = commentText.value.trim()
  if (!content) {
    uni.showToast({ title: '请先写评论内容', icon: 'none' })
    return
  }
  if (submitting.value) return
  submitting.value = true
  try {
    const comment = await commentNote(note.id, content, { showError: true })
    note.comments = [...(note.comments || []), comment]
    note.comment_count = note.comments.length
    commentText.value = ''
    commentingId.value = null
    uni.showToast({ title: '评论已发布', icon: 'none' })
  } catch {
    // 拦截器已提示
  } finally {
    submitting.value = false
  }
}
onShow(load)
</script>

<style scoped>
.page { min-height: 100vh; padding: 18px 16px 40px; box-sizing: border-box; background: #f7f3ea; }
.hero { padding: 20px 18px; border-radius: 18px; background: linear-gradient(135deg, #0b3c5d, #1f7a6e); color: #f7f3ea; }
.hero__eyebrow { display: block; color: #f2d191; font-size: 12px; font-weight: 700; }
.hero__title { display: block; margin-top: 8px; font-size: 23px; font-weight: 700; line-height: 1.45; font-family: "Songti SC", serif; }
.hero__sub { display: block; margin-top: 8px; color: #d5e8e1; font-size: 12px; line-height: 1.7; }
.filter-row { display: flex; align-items: center; justify-content: space-between; margin-top: 12px; }
.filter { padding: 6px 12px; border-radius: 999px; background: #fff; border: 1px solid #e5dccb; color: #6b5b47; font-size: 12px; font-weight: 700; }
.filter--on { background: #b57a2a; border-color: #b57a2a; color: #fffaf0; }
.count { color: #8b97a3; font-size: 11.5px; }
.tip { margin-top: 12px; padding: 26px 16px; background: #fff; border-radius: 14px; color: #8b97a3; font-size: 13px; text-align: center; }
.tip--error { color: #b45309; }
.retry { margin-left: 6px; color: #0b3c5d; font-weight: 700; text-decoration: underline; }
.cards { display: flex; flex-direction: column; gap: 11px; margin-top: 12px; }
.card { padding: 14px; border-radius: 16px; background: #fff; border: 1px solid #ebe4d8; }
.card--featured { border-color: #d9b069; background: linear-gradient(160deg, #fffdf7, #fff8e8); box-shadow: 0 4px 14px rgba(170,120,42,.1); }
.card__head { display: flex; justify-content: space-between; align-items: flex-start; gap: 8px; }
.card__who { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.card__name { color: #0b3c5d; font-size: 13.5px; font-weight: 700; }
.card__meta { color: #8b97a3; font-size: 11px; }
.featured-tag { flex-shrink: 0; padding: 2px 8px; border-radius: 999px; background: #b57a2a; color: #fffaf0; font-size: 10px; font-weight: 700; }
.card__note { display: block; margin-top: 8px; color: #374151; font-size: 13.5px; line-height: 1.75; }
.card__photo { width: 100%; height: 150px; margin-top: 8px; border-radius: 10px; }
.card__actions { display: flex; gap: 14px; margin-top: 10px; padding-top: 8px; border-top: 1px dashed #ede5d9; }
.like-btn, .comment-toggle { font-size: 12px; color: #7b8790; font-weight: 600; }
.like-btn--on { color: #b04532; }
.comments { margin-top: 8px; padding: 8px 10px; border-radius: 10px; background: #faf7f0; }
.comment { padding: 4px 0; font-size: 12px; line-height: 1.65; color: #52606a; }
.comment--teacher { border-left: 2px solid #1f7a6e; padding-left: 7px; color: #235c4e; }
.comment__who { font-weight: 700; }
.comment-form { display: flex; gap: 6px; margin-top: 8px; }
.comment-input { flex: 1; min-width: 0; height: 36px; padding: 0 10px; border-radius: 9px; background: #faf7f0; border: 1px solid #e7dece; font-size: 12px; box-sizing: border-box; }
.comment-submit { flex-shrink: 0; padding: 0 13px; line-height: 36px; border-radius: 9px; background: #0b3c5d; color: #f7f3ea; font-size: 12px; font-weight: 700; }
</style>
