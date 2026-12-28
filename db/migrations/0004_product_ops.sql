-- 0004 v1.7 产品优化：观察笔记、任务规则与运营、报告分享隐私、小测上云、模板上云、AI 观测
-- 说明：仅新增/扩展字段与辅助表，不改现有核心业务字段语义；所有 ALTER 仅执行一次（迁移版本记录）。
SET NAMES utf8mb4;
SET time_zone = '+08:00';

-- 行中：打卡观察笔记 + 可选照片（/uploads 相对路径）
ALTER TABLE checkin
  ADD COLUMN note VARCHAR(500) NOT NULL DEFAULT '' AFTER radius_m,
  ADD COLUMN photo VARCHAR(255) NOT NULL DEFAULT '' AFTER note;

-- 公平规则：每个站点至少需要的盖章成员数（1=原先任一成员点亮即完成；2/3...=全员参与）
ALTER TABLE study_task
  ADD COLUMN min_active_members TINYINT UNSIGNED NOT NULL DEFAULT 1 AFTER spot_ids;

-- 分享隐私：有效期、撤回、访问次数、访问时间
ALTER TABLE study_share
  ADD COLUMN expires_at DATETIME NULL AFTER payload_json,
  ADD COLUMN revoked TINYINT(1) NOT NULL DEFAULT 0 AFTER expires_at,
  ADD COLUMN view_count INT UNSIGNED NOT NULL DEFAULT 0 AFTER revoked,
  ADD COLUMN last_view_time DATETIME NULL AFTER view_count;

-- 教师任务模板上云（替代仅本地存储；可跨浏览器/设备）
CREATE TABLE IF NOT EXISTS task_template (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  name VARCHAR(50) NOT NULL,
  title VARCHAR(100) NOT NULL DEFAULT '',
  group_name VARCHAR(50) NOT NULL DEFAULT '',
  route_key VARCHAR(20) NOT NULL DEFAULT 'custom',
  spot_ids VARCHAR(500) NOT NULL,
  deadline VARCHAR(32) NOT NULL DEFAULT '',
  created_by VARCHAR(50) NOT NULL DEFAULT '',
  create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_tpl_create (create_time),
  KEY idx_tpl_name (name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- 研学小测成绩上云（保留用户逐次记录，支持跨设备证书/报告/教师分析）
CREATE TABLE IF NOT EXISTS quiz_attempt (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id BIGINT UNSIGNED NOT NULL,
  spot_id BIGINT UNSIGNED NULL,
  spot_name VARCHAR(100) NOT NULL DEFAULT '',
  kind VARCHAR(16) NOT NULL DEFAULT 'quiz' COMMENT 'quiz=点位小测 / pretrip=行前预习',
  correct TINYINT UNSIGNED NOT NULL DEFAULT 0,
  total TINYINT UNSIGNED NOT NULL DEFAULT 3,
  answers_json MEDIUMTEXT NOT NULL,
  create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_quiz_user (user_id, create_time),
  KEY idx_quiz_spot (spot_id, create_time),
  CONSTRAINT fk_quiz_user FOREIGN KEY (user_id) REFERENCES `user` (id)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT fk_quiz_spot FOREIGN KEY (spot_id) REFERENCES scenic_spot (id)
    ON DELETE SET NULL ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- 教师小组评价量规与评语
CREATE TABLE IF NOT EXISTS study_task_evaluation (
  task_id BIGINT UNSIGNED NOT NULL,
  teacher_comment VARCHAR(1000) NOT NULL DEFAULT '',
  rubric_json MEDIUMTEXT NOT NULL,
  updated_by VARCHAR(50) NOT NULL DEFAULT '',
  update_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (task_id),
  CONSTRAINT fk_eval_task FOREIGN KEY (task_id) REFERENCES study_task (id)
    ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- 班级名单（应到名单；与已加入成员的昵称自动匹配，缺报名单提示）
CREATE TABLE IF NOT EXISTS study_task_roster (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  task_id BIGINT UNSIGNED NOT NULL,
  name VARCHAR(50) NOT NULL,
  create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_roster_task_name (task_id, name),
  CONSTRAINT fk_roster_task FOREIGN KEY (task_id) REFERENCES study_task (id)
    ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- AI 报告反馈（有用/需改进）
CREATE TABLE IF NOT EXISTS study_report_feedback (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  scope VARCHAR(16) NOT NULL COMMENT 'group / personal',
  owner_id BIGINT UNSIGNED NOT NULL,
  helpful TINYINT(1) NOT NULL DEFAULT 0,
  reason VARCHAR(300) NOT NULL DEFAULT '',
  created_by VARCHAR(50) NOT NULL DEFAULT '',
  create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_feedback_owner (scope, owner_id, create_time)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- AI 可观测性：非流式调用耗时/成功/失败/回退/Token 估算
CREATE TABLE IF NOT EXISTS ai_call_metric (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  kind VARCHAR(24) NOT NULL COMMENT 'quiz/route/vision/report/chat',
  ok TINYINT(1) NOT NULL DEFAULT 1,
  fallback TINYINT(1) NOT NULL DEFAULT 0,
  latency_ms INT UNSIGNED NOT NULL DEFAULT 0,
  tokens INT UNSIGNED NOT NULL DEFAULT 0,
  provider VARCHAR(32) NOT NULL DEFAULT '',
  model VARCHAR(64) NOT NULL DEFAULT '',
  note VARCHAR(200) NOT NULL DEFAULT '',
  create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_ai_metric_kind_time (kind, create_time),
  KEY idx_ai_metric_time (create_time)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
