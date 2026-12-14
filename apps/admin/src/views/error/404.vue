<!--
  404.vue：页面不存在。

  职责：兜底所有未匹配地址，提示后可回首页或返回上一页。
  依赖：router、stores/auth.js、全局样式 .error-page。
  被谁依赖：router 的 /:pathMatch(.*)* 重定向到这里。

  扩展注意：新增路由要放在通配路由之前；通配路由本身不要加 requiresAuth，
  否则未登录用户输错地址会先被送去登录，而不是看到 404。
-->
<template>
  <!-- 居中卡片：错误码 + 说明 + 两个出口 -->
  <div class="error-page">
    <div class="error-page__card">
      <div class="error-page__code">404</div>
      <h1 class="error-page__title">页面不存在</h1>
      <p class="error-page__desc">访问的地址不存在或已被移除。请检查链接，或返回管理端首页继续操作。</p>
      <div class="error-page__actions">
        <el-button type="primary" @click="goHome">返回首页</el-button>
        <el-button @click="$router.back()">返回上一页</el-button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { useRouter } from 'vue-router'
import { useAuthStore } from '../../stores/auth'

const router = useRouter()
const auth = useAuthStore()

// 有 token 回起点页，没 token 回登录页：404 是公开页，两种状态都可能进来。
// replace 是为了不把错误地址留在历史记录里。
function goHome() {
  router.replace(auth.token ? '/welcome' : '/login')
}
</script>
