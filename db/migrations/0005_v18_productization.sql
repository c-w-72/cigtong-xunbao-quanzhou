-- 0005 v1.8 产品化：跨设备身份、审计、班级/学期、笔记互动、作品墙、复习与治理
SET NAMES utf8mb4;
SET time_zone = '+08:00';

-- 学生可选的档案绑定码（已有用户可生成；新设备输入后接管这个学习档案）
ALTER TABLE `user` ADD COLUMN bind_code VARCHAR(12) NULL AFTER avatar,
  ADD UNIQUE KEY uk_user_bind_code (bind_code);

-- 一台设备映射到一个学习档案；user.device_id 仍是主设备
CREATE TABLE IF NOT EXISTS user_device (
  device_id CHAR(36) NOT NULL,
  user_id BIGINT UNSIGNED NOT NULL,
  create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (device_id),
  KEY idx_user_device_user (user_id),
  CONSTRAINT fk_user_device_user FOREIGN KEY (user_id) REFERENCES `user` (id)
    ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
INSERT IGNORE INTO user_device (device_id, user_id) SELECT LOWER(device_id), id FROM `user`;

-- 班级 / 学期 / 归档
ALTER TABLE study_task
  ADD COLUMN class_name VARCHAR(50) NOT NULL DEFAULT '' AFTER group_name,
  ADD COLUMN term VARCHAR(32) NOT NULL DEFAULT '' AFTER class_name,
  ADD KEY idx_task_term (term, class_name);

-- 管理员操作审计（装饰器自动记录所有成功的写操作）
CREATE TABLE IF NOT EXISTS admin_audit_log (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  admin_id BIGINT UNSIGNED NOT NULL,
  admin_name VARCHAR(50) NOT NULL DEFAULT '',
  action VARCHAR(16) NOT NULL DEFAULT '',
  path VARCHAR(255) NOT NULL DEFAULT '',
  status_code SMALLINT UNSIGNED NOT NULL DEFAULT 200,
  create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_audit_admin_time (admin_id, create_time),
  KEY idx_audit_time (create_time)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- 观察笔记互动 + 教师点评 / 优秀作品
ALTER TABLE checkin
  ADD COLUMN featured TINYINT(1) NOT NULL DEFAULT 0 AFTER photo,
  ADD COLUMN featured_by VARCHAR(50) NOT NULL DEFAULT '' AFTER featured,
  ADD COLUMN featured_time DATETIME NULL AFTER featured_by;

CREATE TABLE IF NOT EXISTS note_feedback (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  checkin_id BIGINT UNSIGNED NOT NULL,
  author_type VARCHAR(12) NOT NULL COMMENT 'student / teacher',
  author_id BIGINT UNSIGNED NOT NULL DEFAULT 0,
  author_name VARCHAR(50) NOT NULL DEFAULT '',
  kind VARCHAR(12) NOT NULL COMMENT 'like / comment',
  content VARCHAR(300) NOT NULL DEFAULT '',
  create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_note_feedback_checkin (checkin_id, create_time),
  KEY idx_note_feedback_like (checkin_id, author_type, author_id, kind),
  CONSTRAINT fk_note_feedback_checkin FOREIGN KEY (checkin_id) REFERENCES checkin (id)
    ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
