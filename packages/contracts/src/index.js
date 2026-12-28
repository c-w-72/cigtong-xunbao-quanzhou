/**
 * 管理端与用户端共用的接口路径常量；服务端按同一路径提供接口，不导入本包。
 *
 * 这里的值都是后端 /api 前缀之后的相对路径：管理端 request.js 以 /api 为 baseURL，
 * 用户端 request.js 也按同样约定拼接。新增接口时在这里加常量，两端引用同一个名字；
 * 不要修改已有常量的含义。带 {id} 的路径用函数生成，避免手拼字符串。
 */
export const API = {
  // 脚手架自带（勿删）
  health: '/health',
  adminLogin: '/admin/login',
  adminMe: '/admin/me',
  adminLogout: '/admin/logout',
  adminPassword: '/admin/me/password',

  // 任务二：点位与讲解词
  spots: '/spots',
  spotDetail: (id) => `/spots/${id}`,
  spotGuides: (id) => `/spots/${id}/guides`,
  adminSpots: '/admin/spots',
  adminSpotDetail: (id) => `/admin/spots/${id}`,
  adminSpotStatus: (id) => `/admin/spots/${id}/status`,
  adminSpotSort: (id) => `/admin/spots/${id}/sort`,
  adminUpload: '/admin/upload',
  adminGuides: '/admin/guides',
  adminGuideDetail: (id) => `/admin/guides/${id}`,

  // 任务三：设备、收藏、盖章与导出
  me: '/me',
  favorites: '/favorites',
  favoriteDetail: (spotId) => `/favorites/${spotId}`,
  favoriteStatus: '/favorites/status',
  checkins: '/checkins',
  checkinsMine: '/checkins/mine',
  adminUsers: '/admin/users',
  adminUserStatus: (id) => `/admin/users/${id}/status`,
  adminCheckins: '/admin/checkins',
  adminCheckinsExport: '/admin/checkins/export',

  // 任务四：AI 小导游与问答记录
  aiWelcome: '/ai/welcome',
  aiChat: '/ai/chat',
  // 讯飞语音：TTS 朗读与 ASR 语音输入
  voiceTts: '/tts',
  voiceAsr: '/asr',
  adminAiLogs: '/admin/ai-logs',
  adminAiLogDetail: (id) => `/admin/ai-logs/${id}`,
  adminAiLogBad: (id) => `/admin/ai-logs/${id}/bad`,

  // 选做：教师看板
  adminDashboard: '/admin/dashboard/summary',

  // v1.5：AI 会话历史 / 个性化路线 / 拍照识景
  aiConversations: '/ai/conversations',
  aiConversation: (id) => `/ai/conversations/${id}`,
  aiRoute: '/ai/route',
  aiVision: '/ai/vision',

  // v1.5：研学小组任务
  tasksJoin: '/tasks/join',
  tasksMine: '/tasks/mine',
  adminTasks: '/admin/tasks',
  adminTaskDetail: (id) => `/admin/tasks/${id}`,
  adminTaskStatus: (id) => `/admin/tasks/${id}/status`,
  adminTaskAnalytics: '/admin/tasks/analytics',
  adminTaskReport: (id) => `/admin/tasks/${id}/report`,
  adminTaskShare: (id) => `/admin/tasks/${id}/share`,
  adminTaskShareRevoke: (id) => `/admin/tasks/${id}/share/revoke`,
  adminTaskEvaluation: (id) => `/admin/tasks/${id}/evaluation`,
  adminTaskRoster: (id) => `/admin/tasks/${id}/roster`,
  adminTaskReportFeedback: (id) => `/admin/tasks/${id}/report/feedback`,
  adminTaskTemplates: '/admin/task-templates',
  adminTaskTemplateDetail: (id) => `/admin/task-templates/${id}`,
  adminAiMetrics: '/admin/ai-metrics',
  adminQuizAnalytics: '/admin/quiz-analytics',
  reportsPersonal: '/reports/personal',
  reportsPersonalShare: '/reports/personal/share',
  reportsPersonalShareRevoke: '/reports/personal/share/revoke',
  reportsPersonalFeedback: '/reports/personal/feedback',
  quizAttempts: '/quiz-attempts',
  quizAttemptsMine: '/quiz-attempts/mine',
  checkinPhoto: '/checkins/photo',
  meBindCode: '/me/bind-code',
  meBind: '/me/bind',
  meDetach: '/me/detach',
  meClearLearningData: '/me/clear-learning-data',
  reviewWrongQuestions: '/review/wrong-questions',
  notesWall: '/notes/wall',
  noteDetail: (id) => `/notes/${id}`,
  adminNotes: '/admin/notes',
  adminNoteFeature: (id) => `/admin/notes/${id}/feature`,
  adminNoteComment: (id) => `/admin/notes/${id}/comments`,
  adminAuditLogs: '/admin/audit-logs',
  adminWeeklyReport: '/admin/weekly-report',
  adminTaskExport: (id) => `/admin/tasks/${id}/export`,
  adminTasksArchive: '/admin/tasks/archive',
  sharePage: (token) => `/share/${token}`
}
