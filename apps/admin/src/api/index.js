/**
 * 管理端请求函数集合。
 *
 * 职责：把后端接口包装成页面可直接 await 的函数，路径统一取自 @haisi/starter-contracts。
 * 依赖：../utils/request（Axios 实例，负责 token、统一响应与错误提示）、packages/contracts 的 API 常量。
 * 被谁依赖：stores/auth.js 与后续新增的页面。
 *
 * 扩展注意：新接口先确认后端路由，再把路径加进 packages/contracts 的 API，
 * 然后在这里补一个函数；返回值已经是后端 data 字段，页面不用再解一层。
 */
import { API } from '@haisi/starter-contracts'
import request from '../utils/request'

/**
 * 探测后端与数据库连通状态，用于起点页自检。
 * suppressError: 起点页自己渲染连接状态，不额外弹全局错误提示。
 * @returns {Promise<{ status: string, db: string, version: string }>}
 */
export function fetchHealth() {
  return request.get(API.health, { suppressError: true })
}

/**
 * 管理员登录。
 * @param {{ username: string, password: string }} data 登录表单
 * @returns {Promise<{ token: string, admin: object }>} 由 auth store 负责落地保存
 * @throws 凭证错误时 code 为 401；其余失败由 request 统一提示
 */
export function login(data) {
  return request.post(API.adminLogin, data)
}

/**
 * 拉取当前登录管理员资料，用于刷新页面后确认 token 仍然有效。
 * @returns {Promise<object>} 管理员信息
 */
export function fetchMe() {
  return request.get(API.adminMe)
}

/**
 * 通知后端结束会话。
 * suppressError: 退出时后端失败不该再弹一条错误，本地登录态仍会被清掉。
 * @returns {Promise<void>}
 */
export function logout() {
  return request.post(API.adminLogout, null, { suppressError: true })
}

/**
 * 修改当前管理员密码。
 * @param {{ current_password: string, new_password: string }} data 新旧密码
 * @returns {Promise<void>} 后端不会主动作废旧 token；前端清会话后重新登录
 */
export function changePassword(data) {
  return request.put(API.adminPassword, data)
}

// ---------------------------------------------------------------------------
// 任务二：点位与讲解词
// ---------------------------------------------------------------------------

/** 点位分页列表（含下架）。@param {{page:number,page_size:number,keyword?:string,district?:string,category?:string,status?:0|1}} params */
export function fetchSpots(params) {
  return request.get(API.adminSpots, { params })
}

/** 新增点位。@param {object} data 必填 name/category/district/lng/lat/summary */
export function createSpot(data) {
  return request.post(API.adminSpots, data)
}

/** 整行更新点位。@param {number} id @param {object} data */
export function updateSpot(id, data) {
  return request.put(API.adminSpotDetail(id), data)
}

/** 删除点位；有关联子表时后端返回 409，error.data 里带各类计数。 */
export function deleteSpot(id) {
  return request.delete(API.adminSpotDetail(id))
}

/** 上下架。@param {number} id @param {0|1} status */
export function patchSpotStatus(id, status) {
  return request.patch(API.adminSpotStatus(id), { status })
}

/** 改排序值。@param {number} id @param {number} sortOrder */
export function patchSpotSort(id, sortOrder) {
  return request.patch(API.adminSpotSort(id), { sort_order: sortOrder })
}

/**
 * 上传图片，返回 { url, filename, size }。
 * suppressError: 413/415 的文案由页面自己提示，避免和全局提示重复。
 * @param {File} file 浏览器 File 对象
 */
export function uploadImage(file) {
  const form = new FormData()
  form.append('file', file)
  return request.post(API.adminUpload, form, {
    headers: { 'Content-Type': 'multipart/form-data' },
    suppressError: true
  })
}

/** 讲解词分页列表（带 spot_name）。@param {{page:number,page_size:number,spot_id?:number,keyword?:string}} params */
export function fetchGuides(params) {
  return request.get(API.adminGuides, { params })
}

/** 新增讲解词。@param {object} data 必填 spot_id/title/content */
export function createGuide(data) {
  return request.post(API.adminGuides, data)
}

/** 更新讲解词。@param {number} id @param {object} data */
export function updateGuide(id, data) {
  return request.put(API.adminGuideDetail(id), data)
}

/** 删除讲解词。@param {number} id */
export function deleteGuide(id) {
  return request.delete(API.adminGuideDetail(id))
}

// ---------------------------------------------------------------------------
// 任务三：学生（设备用户）、盖章记录与导出
// ---------------------------------------------------------------------------

/** 学生分页列表。@param {{page:number,page_size:number,keyword?:string,status?:0|1}} params */
export function fetchUsers(params) {
  return request.get(API.adminUsers, { params })
}

/** 启用/停用学生账号。@param {number} id @param {0|1} status */
export function patchUserStatus(id, status) {
  return request.patch(API.adminUserStatus(id), { status })
}

/** 盖章记录分页。@param {{page:number,page_size:number,spot_id?:number,keyword?:string,start?:string,end?:string}} params */
export function fetchCheckins(params) {
  return request.get(API.adminCheckins, { params })
}

/** 导出盖章记录 CSV（responseType=blob，页面用 downloadResponse 落盘）。 */
export function exportCheckins(params) {
  return request.get(API.adminCheckinsExport, { params, responseType: 'blob' })
}

// ---------------------------------------------------------------------------
// 任务四：AI 问答记录
// ---------------------------------------------------------------------------

/** AI 问答记录分页。@param {{page:number,page_size:number,spot_id?:number,is_bad?:0|1,keyword?:string}} params */
export function fetchAiLogs(params) {
  return request.get(API.adminAiLogs, { params })
}

/** AI 问答记录详情（含完整答案与 error_msg）。@param {number} id */
export function fetchAiLog(id) {
  return request.get(API.adminAiLogDetail(id))
}

/** 标/取消差评。@param {number} id @param {boolean} isBad */
export function markAiLogBad(id, isBad) {
  return request.patch(API.adminAiLogBad(id), { is_bad: isBad })
}

// ---------------------------------------------------------------------------
// 教师工作台
// ---------------------------------------------------------------------------

/**
 * 教师工作台聚合数据：{counts, trend, top_spots, recent_checkins, recent_ai_logs}。
 * @returns {Promise<object>}
 */
export function fetchDashboard() {
  return request.get(API.adminDashboard)
}

// ---------------------------------------------------------------------------
// 研学小组任务与学情看板
// ---------------------------------------------------------------------------

/** 小组任务分页（含派生学情进度）。@param {{page:number,page_size:number,status?:0|1|'',keyword?:string}} params */
export function fetchTasks(params) {
  return request.get(API.adminTasks, { params })
}

/** 新建小组任务（title、group_name、spot_ids、deadline）。 */
export function createTask(data) {
  return request.post(API.adminTasks, data)
}

/** 编辑任务/延期：payload 同 createTask；邀请码、状态和成员保持不变。 */
export function updateTask(id, data) {
  return request.put(API.adminTaskDetail(id), data)
}

/** 任务详情：每个点位完成人与成员进度。 */
export function fetchTask(id) {
  return request.get(API.adminTaskDetail(id))
}

/** 班级概览 + 小组排行榜 + 各站点完成率。 */
export function fetchTaskAnalytics() {
  return request.get(API.adminTaskAnalytics)
}

/** 生成小组 AI 研学报告（AI 不可用时后端自动回退规则模板）。 */
export function generateTaskReport(id) {
  return request.post(API.adminTaskReport(id))
}

/** 生成/刷新小组报告的公开只读分享快照，返回 { token, url, report, ... }。 */
export function shareTaskReport(id, report) {
  return request.post(API.adminTaskShare(id), report ? { report } : {})
}

/** 小组分享状态（有效期/撤回/访问次数）。 */
export function fetchTaskShare(id) {
  return request.get(API.adminTaskShare(id))
}

/** 生成/刷新小组报告分享（可带有效期天数：0 永久，默认 30 天）。 */
export function shareTaskReportWithExpiry(id, report, expiresDays) {
  return request.post(API.adminTaskShare(id), {
    ...(report ? { report } : {}),
    expires_days: expiresDays
  })
}

export function revokeTaskShare(id) {
  return request.post(API.adminTaskShareRevoke(id), {})
}

export function saveTaskEvaluation(id, data) {
  return request.put(API.adminTaskEvaluation(id), data)
}

export function saveTaskRoster(id, names) {
  return request.put(API.adminTaskRoster(id), { names })
}

export function fetchTaskTemplates() {
  return request.get(API.adminTaskTemplates)
}

export function createTaskTemplate(data) {
  return request.post(API.adminTaskTemplates, data)
}

export function deleteTaskTemplate(id) {
  return request.delete(API.adminTaskTemplateDetail(id))
}

export function feedbackTaskReport(id, helpful, reason = '') {
  return request.post(API.adminTaskReportFeedback(id), { helpful, reason })
}

export function fetchAiMetrics(days = 7) {
  return request.get(API.adminAiMetrics, { params: { days } })
}

export function fetchQuizAnalytics() {
  return request.get(API.adminQuizAnalytics)
}

/** 导出小组任务成绩表 CSV（Excel 可直接打开）。 */
export function exportTaskGrades(id) {
  return request.get(API.adminTaskExport(id), { responseType: 'blob' })
}

export function fetchAuditLogs(params = {}) {
  return request.get(API.adminAuditLogs, { params })
}

export function fetchWeeklyReport() {
  return request.get(API.adminWeeklyReport)
}

export function archiveTerm(term) {
  return request.post(API.adminTasksArchive, { term })
}

export function fetchNotes(params = {}) {
  return request.get(API.adminNotes, { params })
}

export function featureNote(id, featured) {
  return request.post(API.adminNoteFeature(id), { featured })
}

export function commentNoteAsTeacher(id, content) {
  return request.post(API.adminNoteComment(id), { content })
}
/** 结束/恢复任务（0 已结束，1 进行中）。 */
export function patchTaskStatus(id, status) {
  return request.patch(API.adminTaskStatus(id), { status })
}

/** 删除小组任务（不删学生盖章记录）。 */
export function deleteTask(id) {
  return request.delete(API.adminTaskDetail(id))
}
