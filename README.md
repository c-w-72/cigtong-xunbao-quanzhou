# 海丝智游·泉州 —— 学生项目脚手架

已经配好三端框架、数据库连接、7 张核心表迁移、管理员登录与请求封装；**业务接口、页面和 CSV 导入由你完成**。

> **本项目已实现（软件2501班 第 4 组）**：在脚手架之上完成了 36 条必做接口 + 1 条工作台接口 + 2 条语音接口 + 1 条 AI 研学小测接口（共 40 条）、
> 教师端 6 页（含工作台）与学生端 6 个业务页 + AR 独立页 + 研学电子地图页、上传四道关、GPS 盖章、CSV 导出、AI 小导游 SSE、讯飞 TTS/ASR、
> AR 实景与地理导航，以及 **v1.3 高分增强**（AI 引用溯源/边界徽标、AI 研学小测、首页附近研学点、AR 打卡纪念照），
> 主题为「刺桐寻宝 · 泉州世遗研学」。
> - 云端仓库：https://github.com/c-w-72/cigtong-xunbao-quanzhou （分支 `main`，标签 `v0.1`—`v0.5`、`v1.0`）
> - 本机启动顺序：见 `LOCAL_SETUP.md`
> - 交付手册（八节已填）：`docs/04-交付手册.md`；答辩 PPT 大纲：`docs/05-答辩PPT大纲.md`
> - 作业需求清单：`docs/06-作业需求清单.md`（Word/PDF 在 `docs/附件/`）
> - 项目说明书：`docs/07-项目说明书.md`（Word/PDF 在 `docs/附件/`，含架构图、ER 图与界面截图）
> - 产品需求说明书（PRD）：`docs/08-产品需求说明书.md`（Word/PDF 在 `docs/附件/`，13 页）
> - 项目概要说明书：`docs/09-项目概要说明书.md`（Word/PDF 在 `docs/附件/`，4 页，给老师快速了解）
> - 验收证据：`docs/附件/验收证据表.md`；初始 ER 图：`docs/附件/er-initial.jpg`
> - 端到端验收脚本：`.venv\Scripts\python.exe scripts/acceptance_check.py`
> - 演示数据：课程预置 10 个点位 / 12 条讲解词（`data/*.csv`）+ 6 个扩展世遗点（`scripts/seed_extra_spots.py`，幂等追加）
> - AI 增强：TTS 朗读 / ASR 语音提问（科大讯飞；在 `apps/server/.env` 填 `XF_APP_ID`、`XF_API_KEY`、`XF_API_SECRET`）
> - AR 实景：`apps/server/static/ar/index.html`（识别卡 `docs/附件/AR识别卡.pdf` 可打印；真机需 HTTPS：
>   `.venv\Scripts\python.exe scripts/make_lan_cert.py` 生成证书，再带 `HTTPS_KEY`/`HTTPS_CERT` 环境变量启动 `npm run dev:client`）
> - 大模型：`AI_API_URL / AI_API_KEY / AI_MODEL`（当前接入 DeepSeek 兼容接口；若用讯飞 Spark-X2.6-4B 换三键即可，后端已适配）
> - 高分增强（v1.3）：AI 回答「📎 依据讲解词」「🛡 已守边界」；点位详情「📝 研学小测 · AI 出题」→ 3 题即时判分解析；首页「📍 附近研学点」；AR 识卡后「📸 生成 AR 打卡纪念照」
> - 研学电子地图（v1.4）：`apps/server/static/map/index.html`（本地 Leaflet + OSM 底图）——**真实浏览器定位**（手机 HTTPS + 允许定位权限）显示蓝色「我的位置」+ 精度圈，自动规划到红色★目的地的步行路线/距离/时间/方向；GPS 不可用时自动退到网络 IP 城市级近似（橙色圆点 + 明确标注非 GPS），GPS 成功自动升级；详情与首页附近点均有一键入口

## 0. 环境安装

### Node.js

请到 https://nodejs.org/zh-cn/download 进行下载安装

### uv

请在Powershell运行以下命令下载

```
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

或者

```
pip install uv
```

### MySQL

请到 https://cdn.mysql.com//Downloads/MySQL-8.4/mysql-8.4.13.1-winx64.zip 下载

## 1. 3 分钟跑通三端

前置条件：Node.js `22.12+`、Python `3.11+`（`uv`）、MySQL `8.0/8.4`（库名默认 `haisi_tour_student`，字符集 `utf8mb4`）。（管理端与用户端均直接用命令行 Vite 启动，浏览器预览调试）。以下全部命令在**项目根目录**执行：

```powershell
# ① 建库并创建账号（若老师已分配库和账号，跳过这两行直接配 .env）
mysql -uroot -p -e "CREATE DATABASE IF NOT EXISTS haisi_tour_student DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;"
mysql -uroot -p -e "CREATE USER IF NOT EXISTS 'haisi'@'%' IDENTIFIED BY 'haisi_change_me'; GRANT ALL PRIVILEGES ON haisi_tour_student.* TO 'haisi'@'%'; FLUSH PRIVILEGES;"

# ② 复制并填写数据库连接（DB_HOST / DB_PORT / DB_NAME / DB_USER / DB_PASSWORD）
Copy-Item apps/server/.env.example apps/server/.env

# ③ 启动后端（终端 1，端口 5000）
uv sync                                              # 如系统 Python 低于 3.11 可改用 uv sync --python 3.12
uv run python apps/server/scripts/migrate.py up
uv run python apps/server/scripts/create_admin.py
uv run python apps/server/run.py
```

> 本地直接用 `root` 账号时，可跳过第 ① 步建账号：把 `.env` 里的 `DB_USER=root`、`DB_PASSWORD=<root密码>` 填好后，直接运行 `uv run python apps/server/scripts/init_db.py` 一次完成「建库 → 迁移 → 建管理员」。

前端两套开发服务器都是常驻进程，**务必分别在两个新终端里启动**（先装一次依赖）：

```powershell
# ④ 终端 2：安装依赖并启动管理端（端口 5173）
npm install
npm run dev:admin
```

```powershell
# ⑤ 终端 3：另开一个终端启动用户端（端口 5174）
npm run dev:client
```

验证起点：访问 `http://127.0.0.1:5000/api/health`，返回 `"db": "ok"`；管理端用默认账号 `admin / Admin@123456`（或调试账号 `admin2 / Admin2@123456`，两账号权限相同，登录后请先改密）登录成功。

> 改完后端 `.py` 或 `.env` 必须 `Ctrl+C` 重启后端（已关闭热重载）；前端 `.vue` 自动热更新。

## 2. 常用日常命令

```powershell
# 运行 12 个零依赖动手小实验（无需 MySQL，30 秒看清原理和踩坑对比）
uv run python labs/run.py          # 查看清单
uv run python labs/run.py 02       # 运行单个实验（01—12）
uv run python labs/run.py --all    # 一次性跑完所有命令行实验

# 跑单测、代码规范与两端生产构建
uv run pytest -q
uv run ruff check apps/server/app apps/server/scripts apps/server/tests labs
npm run build
```

## 3. 目录速查（你改哪里）

```text
学生脚手架项目/
├─ apps/
│  ├─ server/app/api/          ← 新增后端蓝图（在 __init__.py 注册，统一前缀 /api）
│  ├─ server/app/repositories/ ← 写参数化 SQL 查询
│  ├─ server/scripts/          ← 迁移、建管理员；你在这里新建 import_csv.py
│  ├─ server/tests/            ← 照着 test_core.py 补你的接口测试
│  ├─ admin/src/               ← views/ 加页面、router/index.js 加路由、AdminLayout.vue 加 menuItems、api/index.js 加请求
│  └─ client/src/              ← pages/ 加页面、pages.json 注册页面与 tabBar、新建 src/api/ 调 utils/request.js
├─ packages/contracts/         ← 两端共享接口路径常量（src/index.js）
├─ db/migrations/              ← 0001_core.sql（禁止修改；新增表/列用 migrate.py create）
├─ db/verify.sql               ← 手动在 MySQL / DBeaver 核对 7 表、迁移、管理员与景点/讲解词行数
├─ data/                       ← scenic_spots.csv（10 景点）、guide_texts.csv（12 讲解词）
├─ labs/                       ← 12 个零依赖小实验 + run.py 统一运行器
└─ docs/                       ← 4 份精简手册（见下文）
```

## 4. 文档地图（只留 4 份，按需翻）

- [`docs/01-任务与接口速查.md`](docs/01-任务与接口速查.md)：5 个阶段任务清单、7 张表字段速查、全部必做接口总览、状态码与 SSE 协议（小组并行开发常驻这一页）。
- [`docs/02-开发实战指南.md`](docs/02-开发实战指南.md)：**第一次加新功能先看这份**，6 步完整写通「景点列表」（含每层可运行骨架与验证命令）、写接口举一反三模板、上传/设备身份/打卡/AI 流式核心骨架与小组 Git 协作约定。
- [`docs/03-排错与自测.md`](docs/03-排错与自测.md)：报错取证步骤、按现象速查排错、`pytest` / `ruff` / `npm run build` 与安全 8 项核对。
- [`docs/04-交付手册.md`](docs/04-交付手册.md)：八节合一纯文字即填即交文档（直接按文字填写分工、ER/行数核对、接口清单、打卡/AI 10 组实测、测试缺陷、日志、答辩与报告要点）。

## 5. 四条硬红线

1. 不修改已执行的 `db/migrations/0001_core.sql`；加表加列走新迁移。
2. 不把数据库密码、`JWT_SECRET`、`AI_API_KEY` 写进前端或提交到 Git。
3. 不删脚手架自带的 5 条接口（`/api/health` 与 4 条管理员认证接口）。
4. 不提交 `.env`、`node_modules`、`.venv`、`dist` 与 `uploads/` 下实测图片。
