# 本机运行环境（软件2501班 第 4 组）

本机没有装 MySQL 服务，用的是 MySQL 官方 zip 便携版；**重启电脑后需要先启动数据库**，否则三端会报连不上库。

## 一、每次开机后按顺序启动

### 1. 数据库（必须先起）

双击或在终端执行：

```powershell
C:\Users\氓\Desktop\实训课程\_tools\start_mysql.cmd
```

- 程序目录：`C:\mysql84`
- 数据目录：`C:\haisi\_tools\mysql-data`（经 ASCII 目录联接访问，避免中文路径导致 `mysqld` 报 datadir 不可用）
- 端口：`127.0.0.1:3306`（与 Docker 里的 dazi-* 容器不冲突，那些用 5432 / 6379 / 8000）
- 已经启动时会直接提示 "already listening"，重复执行无害

### 2. 后端（5000）

```powershell
cd C:\Users\氓\Desktop\实训课程\学生脚手架项目
.\.venv\Scripts\python.exe apps/server/run.py
```

### 3. 管理端（5173）与用户端（5174）

```powershell
npm.cmd run dev:admin     # 教师端 http://localhost:5173
npm.cmd run dev:client    # 学生端 http://localhost:5174
```

> PowerShell 默认禁止运行 `npm.ps1`，所以统一写 `npm.cmd`。

## 二、账号与配置

- 管理员：`admin / Admin@123456`、`admin2 / Admin2@123456`（脚手架默认，登录后可改）
- 数据库：库名 `haisi_tour_student`，账号 `haisi / haisi_change_me`
- 后端配置在 `apps/server/.env`，**已被 .gitignore 忽略，不要提交**

## 三、常用校验命令

```powershell
# 健康检查（应返回 code:0 / db:ok）
curl.exe -s http://127.0.0.1:5000/api/health

# 数据库现状（应为 tables=7 / migrations=1 / admins=2 / spots=10 / guides=12）
cmd /c "C:\mysql84\bin\mysql.exe -uhaisi -phaisi_change_me --default-character-set=utf8mb4 haisi_tour_student < db\verify.sql"

# 重新导入 CSV（幂等，跑两次结果一致）
.\.venv\Scripts\python.exe apps/server/scripts/import_csv.py

# 测试与规范
.\.venv\Scripts\python.exe -m pytest -rxXs
.\.venv\Scripts\python.exe -m ruff check apps/server/app apps/server/scripts apps/server/tests labs
```

> 控制台是 GBK，Python 中文输出会乱码；执行前先 `$env:PYTHONUTF8=1`。

## 四、端口占用

| 端口 | 用途 |
|---|---|
| 3306 | MySQL |
| 5000 | Flask 后端 |
| 5173 | 管理端（教师端）Vite |
| 5174 | 用户端（学生端）Vite |
