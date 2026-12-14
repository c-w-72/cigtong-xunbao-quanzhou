<!--
  403.vue：无权限页。

  职责：提示当前账号没有该页面权限，并提供回首页/返回上一页。
  依赖：router、stores/auth.js、全局样式 .error-page。
  被谁依赖：router 中 /403 命名路由，目前没有地方主动跳转。

  扩展注意：脚手架没有角色体系，正常使用走不到这里；做角色权限时，
  在路由守卫或接口 403 的处理里跳 { name: 'forbidden' }，不要把它接到登录页。
-->
<template>
  <!-- 居中卡片：错误码 + 说明 + 两个出口 -->
  <div class="error-page">
    <div class="error-page__card">
      <div class="error-page__code">403</div>
      <h1 class="error-page__title">无权限访问</h1>
      <p class="error-page__desc">当前账号没有访问该页面的权限。如需开通，请联系管理员。</p>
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

// 有 token 回起点页，没 token 回登录页：403 可能出现在登录态失效之后。
// 用 replace 而不是 push，避免用户点浏览器后退又回到错误页。
function goHome() {
  router.replace(auth.token ? '/welcome' : '/login')
}
</script>
