# 海丝智游·泉州 —— 学生项目脚手架

已经配好三端框架、数据库连接、7 张核心表迁移、管理员登录与请求封装；**业务接口、页面和 CSV 导入由你完成**。

> **本项目已实现（软件2501班 第 4 组）**：在脚手架之上完成了 36 条必做接口 + 教师工作台/语音/AI 小测/多轮/路线/识景，以及 v1.5 八项增强、v1.6 高分功能扩展、v1.7 产品优化、v1.8 产品化等 **共 90 条接口**；
> 教师端 **8 页**（工作台 + 7 张业务页，含「小组任务」「研学笔记」）；学生端 **15 个业务页**（另含错题本、观察笔记作品墙）+ AR 独立页 + 研学电子地图页；**19 张表**（7 核心 + 0002 任务 2 + 0003 分享 1 + 0004 运营 6 + 0005 身份/审计/互动 3）；
> 上传四道关、GPS 盖章、CSV 导出、AI 小导游 SSE、讯飞 TTS/ASR、AR 实景与地理导航；**pytest 107 passed**。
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
> - 研学电子地图（v1.4）：`apps/server/static/map/index.html`（本地 Leaflet + OSM 底图）——**真实浏览器定位**（手机 HTTPS + 允许定位权限）显示蓝色「我的位置」+ 精度圈，自动规划到红色★目的地的步行路线/距离/时间/方向；无法获取 GPS 时不再用网络 IP 推测「我的位置」，避免 IP 城市级误定位；浏览器返回精度差于 500 米（例如部分电脑只能给出 ±92 公里）时同样拒绝作为位置或路线起点并明确提示；详情与首页附近点均有一键入口。**v1.8 增补**：选中点位或路线下一站后，页面底部「🧭 在百度地图看路线」/「🧭 百度地图去下一站」有精确 GPS 时带起终点坐标跳转百度地图，直接显示步行路线、距离与预计时间；未授权、超时或精度不足时也会打开百度地图的该点位页（可在百度地图内点「到这去」查看路线与距离），不会卡住不跳转；无需百度 AK
> - **v1.5 增强（2026-12-23，全部实现）**：
>   1. **多站路线地图 + 逐站打卡 + 到点提醒**：首页每条路线「🗺 地图走这条线」→ `/static/map/index.html?route=海丝桥梁线`（或 AI 路线的 `?spots=83,3,6&title=...`）；多站连线/总里程/时间，底部逐站清单与进度，GPS 距下一站 ≤500 米出现一键「✅ 到站打卡」，≤150 米到点提醒；地图只使用真实 GPS，未定位时不显示“我的位置”和从当前位置出发的距离。
>   2. **讲解词连续播放 + 倍速**：详情页工具条「▶ 连续播放 / ⏹ 停止连播」+ `1x / 1.25x / 1.5x`，逐段自动播、当前段高亮。
>   3. **研学通关证书 / 成绩单长图**：护照页「🎓 生成证书」→ 750 宽 Canvas 长图（盖章墙、进度、小测最佳成绩）→ 长按/下载 PNG。
>   4. **AI 个性化路线**：首页「🧭 AI 规划路线」→ 选兴趣 + 1—8 小时 → 2—6 站路线、每站推荐理由与停留分钟，并可一键上地图。
>   5. **教师端小组任务 + 学情看板**：`/tasks` 新页（新建任务 / 路线模板或自定义点位 / 6 位邀请码 / 进度条 / 学情抽屉 / 结束恢复删除）；学生首页「🎯 小组任务」输邀请码加入看小组与个人盖章进度。
>   6. **AI 语音问答转正式多轮对话 + 会话历史**：同会话自动携带最近 4 轮上下文；AI 页「＋ 新会话」「🕘 历史会话」列表/恢复/跨点位刷新欢迎语。
>   7. **拍照识景（AI 视觉）**：首页「📷 拍照识景」→ 拍照/相册 → 本地压缩 → 匹配 16 个上架点位并给出置信度、证据、短讲解；未匹配诚实提示。
>   8. 迁移 `0002_study_tasks.sql`：新增 `study_task`、`study_task_member` 两表；进度由「成员 × checkin」实时派生，不落冗余表。
> - **v1.5 权威补丁说明与验收记录**：[`docs/10-v1.5增强说明与验收记录.md`](docs/10-v1.5增强说明与验收记录.md)（含 11 条新接口、实机/真实 AI 验收数据与 15 张新截图说明）。原 `06—09` 文档正文为 v1.4 基线，其中接口/测试/页面/表数量以该 v1.5 文档为准。
> - **项目详细设计说明书（单模块 · 含 UML）**：[`docs/11-详细设计说明书-小组研学任务与学情看板.md`](docs/11-详细设计说明书-小组研学任务与学情看板.md)；Word/PDF 在 `docs/附件/刺桐寻宝泉州_详细设计说明书_小组研学任务与学情看板.docx` / `.pdf`（10 张 UML/E-R 图：用例图、类图、组件图、部署图、活动图、状态机图、3 张顺序图与 E-R 图；UML 源码见 `docs/详细设计/UML/`）。
> - **项目使用说明书（v1.8，2026-12-29）**：[`docs/附件/刺桐寻宝泉州_项目使用说明书_v1.8.pdf`](docs/附件/刺桐寻宝泉州_项目使用说明书_v1.8.pdf)（48 页，Word 同目录；含学生端 15 页/教师端 8 页的功能介绍、交互步骤、27 张截图、常见问题与权限隐私说明；原始截图见 `docs/附件/使用说明书截图/`）。
> - **项目演示流程（v1.8，2026-12-30）**：[`docs/附件/刺桐寻宝泉州_项目演示流程_v1.8.pdf`](docs/附件/刺桐寻宝泉州_项目演示流程_v1.8.pdf)（5 页，Word 同目录；8 分钟标准版 + 5 分钟精简版、逐步操作、口播提示、异常兜底与评委追问）。
> - **v1.5.1 质量优化（2026-12-24）**：学情投影点位批量 `IN` 查询、`checkin` 聚合提前按路线点位过滤（列表最多 5 条 / 详情最多 4 条 SELECT，无 N+1）；邀请码并发撞码捕获唯一键冲突自动换码重试（最多 5 次，仍失败返回 503）；管理端列表/学生任务页增加请求序号防竞态、写操作异常处理；pytest **94 passed**（新增撞码重试与点位批量查询测试）。详见 `docs/10-v1.5增强说明与验收记录.md` 第七节。
> - **v1.5.2 八项增强体验优化（2026-12-24）**：①⑥ 多站地图未定位也先画站间路线/里程，跨区绕行时标注直线合计提示；③ 连续播放失败不再误当正常结束续播、防重复回退、手动单段朗读退出连播（Edge 真实 TTS 1.5x 连续播两段并停止实测）；⑦ 会话历史列表改为固定最多 4 条查询消除逐会话 N+1；全量 pytest 94 passed、ruff、build 通过。
> - **v1.6 高分功能扩展（2026-12-24）**：AI 小组/个人研学报告 + 规则模板回退；9 枚研学勋章与 Canvas 足迹成就海报；AI 语音导游模式（识别后自动发送、回答后自动朗读）；AI 行程动态重排（避开已点亮点位）；教师端任务编辑/延期/复制、表单模板保存、全量概览+小组排行榜+各站点完成率图表、未打卡提醒清单一键复制；PWA 离线研学包（16 点位/18 讲解词/个人摘要缓存 + 断网回退 + 生产 Service Worker）；小组/个人研学成果公开只读分享页。新增 7 条接口、1 张 `study_share` 表（迁移 0003）、2 个学生端页面、4 条 pytest，共 **58 条接口 / 98 passed**；详见 `docs/12-v1.6高分功能扩展说明与验收记录.md`。
> - **v1.7 产品优化（2026-12-28）**：首页信息架构收拢与「我的研学」中心；3 分钟演示模式（教师/学生双角色各 5 步）；AI 报告可信标识/反馈与教师量规评语；分享有效期/撤回/访问计数；行前小测上云 + 打卡观察笔记/照片；排行榜三榜（完成/参与/进步）+ 每站至少 N 人同站打卡的公平规则；云端任务模板、应到名单核对、批量邀请卡二维码、按站点分组提醒；AI 可观测性面板（成功率/耗时/Token/小测分析）；PWA 更新提示/安装引导；构建 vendor 分包、无障碍样式与 E2E 冒烟脚本。新增 16 接口、迁移 0004 的 6 张表（共 74 接口 / 16 表 / 13 业务页 / **103 passed**），详见 `docs/13-v1.7产品优化交付说明与验收记录.md`。
> - **v1.8 产品化（2026-12-28）**：跨设备学生档案绑定码 + 解绑/新建档案；清除学习数据；错题本+复习计划（AI 同点位再练）；观察笔记作品墙（点赞/互评/教师点评/优秀作品，教师端 `/notes`）；教师端管理员操作自动审计日志、成绩表 CSV 导出、班级/学期字段与按学期归档、可打印班级周报；英文导览（6 个核心点位）+ 闽南语文化词卡；微信兼容提示与权限拒绝降级引导。新增 16 接口（共 90）、迁移 0005 三表（共 19）、学生端 2 页（共 15）、教师端 1 页（共 8）、4 条测试（**107 passed**）。多教师账号/角色未做，真机人工验收清单见 docs/14。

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

# 跑单测（v1.8 共 107 passed）、代码规范与两端生产构建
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
├─ db/migrations/              ← 0001_core.sql（禁止修改）+ 0002_study_tasks.sql（v1.5 新增 2 张小组任务表）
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
- [`docs/10-v1.5增强说明与验收记录.md`](docs/10-v1.5增强说明与验收记录.md)：v1.5 八项增强的接口增量、表结构、实现要点、真实 AI/浏览器/CDP 验收与复现命令。

## 5. 四条硬红线

1. 不修改已执行的 `db/migrations/0001_core.sql`；加表加列走新迁移。
2. 不把数据库密码、`JWT_SECRET`、`AI_API_KEY` 写进前端或提交到 Git。
3. 不删脚手架自带的 5 条接口（`/api/health` 与 4 条管理员认证接口）。
4. 不提交 `.env`、`node_modules`、`.venv`、`dist` 与 `uploads/` 下实测图片。
