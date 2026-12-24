-- 0003 研学成果报告与公开分享（v1.6）：保存小组/个人报告的只读分享快照
-- 说明：只新增 study_share 一张表，不改核心表；scope=group 时 owner_id=study_task.id，
-- scope=personal 时 owner_id=user.id；同一 owner 复用一条分享记录、保留原 token 方便反复分享。
SET NAMES utf8mb4;
SET time_zone = '+08:00';

CREATE TABLE IF NOT EXISTS study_share (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  token CHAR(32) NOT NULL COMMENT '公开只读分享 token（secrets.token_hex(16)）',
  scope VARCHAR(16) NOT NULL COMMENT 'group 小组研学报告 / personal 个人成长报告',
  owner_id BIGINT UNSIGNED NOT NULL COMMENT 'scope=group 为任务 id；personal 为用户 id',
  title VARCHAR(120) NOT NULL,
  group_name VARCHAR(100) NOT NULL DEFAULT '',
  created_by VARCHAR(50) NOT NULL DEFAULT '',
  payload_json MEDIUMTEXT NOT NULL COMMENT '脱敏后的报告与统计快照 JSON，不含设备号',
  create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_share_token (token),
  UNIQUE KEY uk_share_owner (scope, owner_id),
  KEY idx_share_update (update_time)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
