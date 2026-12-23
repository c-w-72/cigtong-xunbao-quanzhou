-- 0002 研学小组任务：教师发布小组路线任务，学生凭邀请码加入，学情由任务成员与既有盖章记录实时派生
-- 说明：只新增任务与成员两张表，不改动 7 张核心表；进度不落冗余快照，始终按 checkin 真实记录计算。
SET NAMES utf8mb4;
SET time_zone = '+08:00';

CREATE TABLE IF NOT EXISTS study_task (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  title VARCHAR(100) NOT NULL,
  group_name VARCHAR(50) NOT NULL,
  spot_ids VARCHAR(500) NOT NULL COMMENT '按路线顺序保存的点位 id，逗号分隔',
  join_code CHAR(6) NOT NULL COMMENT '学生凭此 6 位邀请码加入小组任务',
  deadline DATETIME NULL,
  status TINYINT(1) NOT NULL DEFAULT 1 COMMENT '1 进行中 / 0 已结束',
  created_by VARCHAR(50) NOT NULL DEFAULT '',
  create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_join_code (join_code),
  KEY idx_status_deadline (status, deadline),
  KEY idx_create_time (create_time)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS study_task_member (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  task_id BIGINT UNSIGNED NOT NULL,
  user_id BIGINT UNSIGNED NOT NULL,
  join_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_task_user (task_id, user_id),
  KEY idx_member_user (user_id),
  CONSTRAINT fk_stm_task FOREIGN KEY (task_id) REFERENCES study_task (id)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT fk_stm_user FOREIGN KEY (user_id) REFERENCES `user` (id)
    ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
