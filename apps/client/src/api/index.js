/**
 * 学生端接口封装：所有页面只调这里的函数，不直接写 uni.request。
 *
 * 路径与后端 /api 一一对应；返回值已经是统一结构里的 data。
 * 依赖：utils/request.js（get/post/put/del）。
 */

import { get, post, put, del } from '../utils/request'

// ---------- 点位 ----------

/** 上架点位分页。options 透传给 request（列表页用 showError:false 交给页内错误态）。 */
export function fetchSpots(params = {}, options = {}) {
  return get('/spots', { page: 1, page_size: 50, ...params }, options)
}

/** 点位详情（含 guides 与 is_favorite）。@param {number} id */
export function fetchSpotDetail(id, options = {}) {
  return get(`/spots/${id}`, null, options)
}

/** 某点位的讲解词分页。@param {number} id */
export function fetchSpotGuides(id, params = {}) {
  return get(`/spots/${id}/guides`, { page: 1, page_size: 50, ...params })
}

// ---------- 收藏 ----------

export function fetchFavorites(options = {}) {
  return get('/favorites', null, options)
}

export function addFavorite(spotId) {
  return post('/favorites', { spot_id: spotId })
}

export function removeFavorite(spotId) {
  return del(`/favorites/${spotId}`)
}

// ---------- 盖章 ----------

/** 半径内盖章；超半径时后端返回 400，错误里带 data.distance_m。 */
export function createCheckin(payload) {
  return post('/checkins', payload, { showError: false })
}

export function fetchMyCheckins(params = {}, options = {}) {
  return get('/checkins/mine', { page: 1, page_size: 50, ...params }, options)
}

// ---------- 个人资料 ----------

export function fetchMe(options = {}) {
  return get('/me', null, options)
}

export function updateMe(payload) {
  return put('/me', payload)
}

// ---------- AI 小导游 ----------

export function fetchAiWelcome(spotId) {
  return get('/ai/welcome', spotId ? { spot_id: spotId } : null)
}

/** AI 研学小测：按点位讲解词生成 3 道单选题（后端缓存无，每次实时生成，10 次/分钟限流）。 */
export function generateQuiz(spotId, options = {}) {
  return post('/ai/quiz', { spot_id: spotId }, options)
}

/** 会话历史列表（按最后消息时间倒序）。 */
export function fetchAiConversations(params = {}, options = {}) {
  return get('/ai/conversations', { page: 1, page_size: 20, ...params }, options)
}

/** 单个会话详情（含全部问答与引用/边界字段）。 */
export function fetchAiConversation(conversationId, options = {}) {
  return get(`/ai/conversations/${conversationId}`, null, options)
}

/** AI 个性化路线：{ interest, hours } → { title, summary, stops:[{spot,reason,stay_minutes}] }。 */
export function generateRoutePlan(payload, options = {}) {
  return post('/ai/route', payload, options)
}

/** AI 拍照识景：image 为压缩后的 JPEG/PNG data URL。 */
export function recognizeSpot(image, options = {}) {
  return post('/ai/vision', { image }, options)
}

// ---------- 研学小组任务 ----------

export function joinStudyTask(code, options = {}) {
  return post('/tasks/join', { code }, options)
}

export function fetchMyTasks(options = {}) {
  return get('/tasks/mine', null, options)
}

// ---------- 研学成果报告与公开分享（v1.6） ----------

/** 生成个人 AI 研学成长报告；quiz 传本地小测摘要（attempts/bestCorrect/bestTotal/totalCorrect）。 */
export function generatePersonalReport(quiz, options = {}) {
  return post('/reports/personal', quiz ? { quiz } : {}, options)
}

/** 生成个人报告公开只读分享链接（可附带已生成的 report 避免重复调用 AI）。 */
export function sharePersonalReport(payload = {}, options = {}) {
  return post('/reports/personal/share', payload, options)
}

// ---------- v1.7 学习数据与隐私 ----------

/** 保存一轮小测/行前预习成绩到云端（由后端累计最佳/总答对数）。 */
export function postQuizAttempt(payload, options = {}) {
  return post('/quiz-attempts', payload, options)
}

/** 云端小测统计与最近记录（跨设备）。 */
export function fetchMyQuizAttempts(options = {}) {
  return get('/quiz-attempts/mine', null, options)
}

export function fetchPersonalShareInfo(options = {}) {
  return get('/reports/personal/share', null, options)
}

export function revokePersonalShare(options = {}) {
  return post('/reports/personal/share/revoke', {}, options)
}

export function feedbackPersonalReport(helpful, reason = '', options = {}) {
  return post('/reports/personal/feedback', { helpful, reason }, options)
}

// ---------- v1.8 跨设备身份 / 数据治理 / 错题 / 作品墙 ----------

export function fetchBindCode(options = {}) {
  return get('/me/bind-code', null, options)
}

export function bindExistingProfile(code, options = {}) {
  return post('/me/bind', { code }, options)
}

export function detachProfile(options = {}) {
  return post('/me/detach', {}, options)
}

export function clearLearningData(options = {}) {
  return post('/me/clear-learning-data', {}, options)
}

export function fetchWrongQuestions(options = {}) {
  return get('/review/wrong-questions', null, options)
}

export function fetchNotesWall(params = {}, options = {}) {
  return get('/notes/wall', { page: 1, page_size: 20, ...params }, options)
}

export function likeNote(noteId) {
  return post(`/notes/${noteId}/like`, {})
}

export function unlikeNote(noteId) {
  return del(`/notes/${noteId}/like`)
}

export function commentNote(noteId, content, options = {}) {
  return post(`/notes/${noteId}/comments`, { content }, options)
}
