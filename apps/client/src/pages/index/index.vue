<!--
  pages/index/index.vue：用户端启动页，也是工程里唯一的起点页面。

  职责：验证前端代理、后端 /api/health 与本地设备号（X-Device-Id）已就绪，并指出加页面、
  加请求、加 TabBar 的三个入口。本页不含业务数据，任务二会由你替换成景点首页。
  依赖：utils/request.js（复用 /api/health）、utils/device.js、styles/global.css；
  页面已在 src/pages.json 的 pages[0] 注册。
  扩展与跨端：新页面放到 src/pages/ 下，再到 pages.json 注册；布局只用 view / text 这类
  内置组件，不要用 div / span，H5 和微信小程序才能共用同一份模板。
-->

<template>
  <!-- 品牌区：标识、标题和一句话说明当前状态 -->
  <view class="starter">
    <view class="starter__mark">海</view>
    <text class="starter__eyebrow">STARTER</text>
    <text class="starter__title">海丝智游·泉州</text>
    <text class="starter__lead">用户端脚手架已经跑起来了。现在只有一个空白起点页，业务页面由你添加。</text>

    <!-- 实时连通自检卡：演示 request.js 与 device.js 协同，帮助第一天立刻确认前后端连通 -->
    <view class="status-card" :class="`is-${healthState}`">
      <view class="status-card__head">
        <text class="status-card__title">{{ healthTitle }}</text>
        <text class="status-card__retry" @click="checkHealth">{{ healthState === 'loading' ? '检测中…' : '刷新' }}</text>
      </view>
      <text class="status-card__desc">{{ healthDetail }}</text>
      <text class="status-card__device">当前设备标识（脱敏）：{{ maskedDevice }}</text>
    </view>

    <!-- 起步步骤：按“页面 → 请求 → 导航”的顺序给出下一步入口 -->
    <view class="starter__steps">
      <view class="step">
        <text class="step__no">01</text>
        <view>
          <text class="step__title">加页面</text>
          <text class="step__desc">在 pages/ 新建页面，再到 pages.json 注册路由。</text>
        </view>
      </view>
      <view class="step">
        <text class="step__no">02</text>
        <view>
          <text class="step__title">加请求</text>
          <text class="step__desc">在 src/api/ 新建模块，使用 src/utils/request.js（提供 get/post/put/del）。</text>
        </view>
      </view>
      <view class="step">
        <text class="step__no">03</text>
        <view>
          <text class="step__title">加 TabBar</text>
          <text class="step__desc">页面准备好后，再到 pages.json 配置 tabBar。</text>
        </view>
      </view>
    </view>

    <!-- 文档与实验提示 -->
    <text class="starter__hint">契约与写法见 docs/01-任务与接口速查.md 与 docs/02-开发实战指南.md；命令行可运行 labs/run.py 与 uv run pytest -q。</text>
  </view>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { getDeviceId, maskDeviceId } from '../../utils/device'
import { get } from '../../utils/request'

const healthState = ref('loading')
const healthDetail = ref('正在经由 Vite 代理探测 /api/health …')
const maskedDevice = ref(maskDeviceId(getDeviceId()))

const healthTitle = computed(() => {
  if (healthState.value === 'loading') return '正在检测后端连接…'
  if (healthState.value === 'ok') return '后端与数据库已连通（db: ok）'
  if (healthState.value === 'degraded') return '后端活着，但数据库未连通'
  return '后端未连接（请先启动 5000）'
})

async function checkHealth() {
  healthState.value = 'loading'
  healthDetail.value = '正在经由 Vite 代理探测 /api/health …'
  try {
    const data = await get('/health', null, { showError: false })
    if (data && data.db === 'ok') {
      healthState.value = 'ok'
      healthDetail.value = `服务版本 ${data.version || 'starter'}；可以直接开始导入 CSV 与开发首页列表。`
    } else {
      healthState.value = 'degraded'
      healthDetail.value = '请检查 MySQL 是否启动，以及 apps/server/.env 的 DB_* 配置。'
    }
  } catch (err) {
    healthState.value = 'error'
    const suffix = err?.message ? `（返回：${err.message}）` : ''
    healthDetail.value = `请在项目根目录运行 uv run python apps/server/run.py，确认 5000 端口已启动${suffix}。`
  }
}

onMounted(checkHealth)
</script>

<style scoped>
/* 起步页样式：类名采用“块__元素”的写法，新增页面可以沿用同一套命名习惯。 */
.starter {
  min-height: 100vh;
  padding: 64px 24px 48px;
  background:
    radial-gradient(circle at 50% 0%, rgba(42, 157, 143, 0.18), transparent 55%),
    #f7f3ea;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
}

.starter__mark {
  width: 64px;
  height: 64px;
  border-radius: 18px;
  background: #0b3c5d;
  color: #f7f3ea;
  font-family: "Songti SC", serif;
  font-size: 30px;
  line-height: 64px;
  text-align: center;
}

.starter__eyebrow {
  margin-top: 24px;
  color: #2a9d8f;
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.18em;
}

.starter__title {
  margin-top: 10px;
  color: #0b3c5d;
  font-family: "Songti SC", "STSong", serif;
  font-size: 34px;
  font-weight: 700;
}

.starter__lead {
  margin-top: 14px;
  color: #6b7280;
  font-size: 15px;
  line-height: 1.8;
}

.status-card {
  width: 100%;
  box-sizing: border-box;
  margin-top: 24px;
  padding: 16px;
  background: #ffffff;
  border: 1px solid #e5e0d5;
  border-radius: 14px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.status-card.is-ok {
  border-color: #b7e4c7;
  background: #f2fbf5;
}

.status-card.is-degraded {
  border-color: #f4d38c;
  background: #fffaf0;
}

.status-card.is-error {
  border-color: #f3b5ad;
  background: #fff5f4;
}

.status-card__head {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.status-card__title {
  color: #0b3c5d;
  font-size: 15px;
  font-weight: 700;
}

.status-card__retry {
  color: #2a9d8f;
  font-size: 13px;
  cursor: pointer;
}

.status-card__desc,
.status-card__device {
  color: #4b5563;
  font-size: 13px;
  line-height: 1.6;
}

.status-card__device {
  color: #6b7280;
  font-family: monospace;
}

.starter__steps {
  width: 100%;
  margin-top: 24px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.step {
  display: flex;
  gap: 14px;
  padding: 18px;
  background: #ffffff;
  border: 1px solid #e5e0d5;
  border-radius: 14px;
  box-shadow: 0 6px 24px rgba(11, 60, 93, 0.06);
}

.step__no {
  color: #e76f51;
  font-size: 12px;
  font-weight: 700;
}

.step__title {
  display: block;
  color: #0b3c5d;
  font-size: 16px;
  font-weight: 700;
}

.step__desc {
  display: block;
  margin-top: 6px;
  color: #6b7280;
  font-size: 13px;
  line-height: 1.7;
}

.starter__hint {
  margin-top: 24px;
  color: #6b7280;
  font-size: 12px;
  line-height: 1.7;
}
</style>
