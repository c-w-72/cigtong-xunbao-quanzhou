<!--
  WelcomeView.vue：登录后的起点页。

  职责：实时确认后端与数据库连通状态，并告诉你在脚手架里下一步改哪里（菜单、页面、请求、接口），
  本身不含任何业务功能。
  依赖：api/index.js 的 fetchHealth（复用已有 /api/health）；由 router 的 /welcome 渲染，外层是 AdminLayout。
  被谁依赖：router 的默认重定向指向它，403/404 的“返回首页”也回到这里。

  扩展注意：第一张业务页面做好后，可以把这里替换成工作台，
  但要让 router 的重定向、面包屑首页链接与 403/404 的 goHome 一起改，避免死链。
-->
<template>
  <!-- 单栏说明卡：标题 + 实时连通自检条 + 四个下一步入口 + 文档指针 -->
  <section class="welcome">
    <p class="welcome__eyebrow">STARTER</p>
    <h1>脚手架已经跑起来了</h1>
    <p class="welcome__lead">
      现在只有登录和空布局。下一步按 5 个任务阶段推进：加菜单、加路由、加页面、加接口，边写边用命令行自检。
    </p>

    <!-- 实时连通自检条：只调已有 /api/health，帮助第一天立刻确认前后端代理与数据库状态 -->
    <div class="health-bar" :class="`is-${healthState}`">
      <div class="health-bar__main">
        <span class="health-bar__dot" />
        <div>
          <strong>{{ healthTitle }}</strong>
          <p>{{ healthDetail }}</p>
        </div>
      </div>
      <el-button size="small" :loading="healthState === 'loading'" @click="checkHealth">
        重新检测
      </el-button>
    </div>

    <!-- 入口网格：四步对应文档里的最小改动路径，纯静态文案 -->
    <div class="welcome__grid">
      <article>
        <span>01</span>
        <h2>加一个菜单</h2>
        <p>在 <code>layouts/AdminLayout.vue</code> 的 <code>menuItems</code> 中增加一项。</p>
      </article>
      <article>
        <span>02</span>
        <h2>加一个页面</h2>
        <p>在 <code>views/</code> 新建组件，再到 <code>router/index.js</code> 注册路由。</p>
      </article>
      <article>
        <span>03</span>
        <h2>加一个请求</h2>
        <p>在 <code>api/index.js</code> 增加函数，页面里调用它。</p>
      </article>
      <article>
        <span>04</span>
        <h2>加一个接口</h2>
        <p>后端在 <code>app/api/</code> 新建蓝图，写查询并在 <code>apps/server/app/api/__init__.py</code> 注册。</p>
      </article>
    </div>

    <p class="welcome__hint">
      契约与步骤见 <code>docs/01-任务与接口速查.md</code>、<code>docs/02-开发实战指南.md</code>；
      随时运行 <code>uv run pytest -q</code> 跑单测，
      或 <code>uv run python labs/run.py</code> 跑 12 个零依赖小实验。
    </p>
  </section>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { fetchHealth } from '../../api'

const healthState = ref('loading')
const healthInfo = ref(null)
const healthError = ref('')

const healthTitle = computed(() => {
  if (healthState.value === 'loading') return '正在探测后端 /api/health …'
  if (healthState.value === 'ok') return '后端与 MySQL 已连通（db: ok）'
  if (healthState.value === 'degraded') return '后端已启动，但 MySQL 未连通（db: error）'
  return '无法连接到后端 /api/health'
})

const healthDetail = computed(() => {
  if (healthState.value === 'loading') return '请求会经过 Vite 代理转发到 127.0.0.1:5000。'
  if (healthState.value === 'ok') {
    return `服务版本 ${healthInfo.value?.version || 'starter'}；任务一环境判据已达成，可以进入 CSV 导入与第一个功能。`
  }
  if (healthState.value === 'degraded') {
    return '请检查 MySQL 服务是否已启动、apps/server/.env 里的 DB_* 配置是否正确，改完重启后端。'
  }
  const suffix = healthError.value ? `（返回：${healthError.value}）` : ''
  return `请先在根目录执行 uv run python apps/server/run.py，确认 5000 端口已监听${suffix}。`
})

async function checkHealth() {
  healthState.value = 'loading'
  healthError.value = ''
  try {
    const data = await fetchHealth()
    healthInfo.value = data
    healthState.value = data?.db === 'ok' ? 'ok' : 'degraded'
  } catch (err) {
    healthInfo.value = null
    healthError.value = err?.message || ''
    healthState.value = 'error'
  }
}

onMounted(checkHealth)
</script>

<style scoped>
.welcome {
  max-width: 980px;
  padding: 48px;
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-card);
}

.welcome__eyebrow {
  margin-bottom: 12px;
  color: var(--color-secondary);
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.18em;
}

h1 {
  color: var(--color-primary);
  font-family: "Songti SC", "STSong", serif;
  font-size: 34px;
}

.welcome__lead {
  max-width: 720px;
  margin-top: 16px;
  color: var(--color-muted);
  font-size: 16px;
  line-height: 1.8;
}

.health-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  margin-top: 24px;
  padding: 16px 20px;
  border-radius: var(--radius-md);
  border: 1px solid var(--color-border);
  background: #fbf8f1;
}

.health-bar.is-ok {
  border-color: #b7e4c7;
  background: #f2fbf5;
}

.health-bar.is-degraded {
  border-color: #f4d38c;
  background: #fffaf0;
}

.health-bar.is-error {
  border-color: #f3b5ad;
  background: #fff5f4;
}

.health-bar__main {
  display: flex;
  align-items: flex-start;
  gap: 12px;
}

.health-bar__dot {
  flex-shrink: 0;
  width: 10px;
  height: 10px;
  margin-top: 6px;
  border-radius: 50%;
  background: #9ca3af;
}

.health-bar.is-ok .health-bar__dot {
  background: #2a9d8f;
}

.health-bar.is-degraded .health-bar__dot {
  background: #d97706;
}

.health-bar.is-error .health-bar__dot {
  background: #dc2626;
}

.health-bar__main strong {
  color: var(--color-primary);
  font-size: 14px;
}

.health-bar__main p {
  margin-top: 4px;
  color: var(--color-muted);
  font-size: 13px;
  line-height: 1.6;
}

.welcome__grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
  margin-top: 24px;
}

article {
  padding: 20px;
  background: #fbf8f1;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
}

article span {
  color: var(--color-accent);
  font-size: 12px;
  font-weight: 700;
}

h2 {
  margin: 8px 0;
  color: var(--color-primary);
  font-size: 18px;
}

article p,
.welcome__hint {
  color: var(--color-muted);
  line-height: 1.8;
}

code {
  padding: 2px 6px;
  background: #eee8dc;
  border-radius: 4px;
  color: var(--color-primary);
}

.welcome__hint {
  margin-top: 24px;
  font-size: 13px;
}
</style>
