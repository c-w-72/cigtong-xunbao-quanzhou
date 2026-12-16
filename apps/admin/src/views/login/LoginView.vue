<!--
  LoginView.vue：管理员登录页。

  职责：收集用户名/密码、调用 auth store 登录、按 redirect 参数回到原页面，
  并选择性地记住用户名（只存用户名，不存密码）。
  依赖：stores/auth.js、Element Plus 表单与提示、router 的查询参数。
  被谁依赖：router 中 path 为 /login 的公开路由。

  扩展注意：登录后落到哪个页面由 resolveRedirect 决定，默认 /welcome；
  新增的登录后校验（验证码、角色分流等）应改这里与 store，而不是在页面里直接调 axios。
-->
<template>
  <!-- 页面左右分栏：左侧品牌介绍，右侧登录卡片 -->
  <div class="login-page">
    <!-- 品牌区：纯展示，数值文案与脚手架现状保持一致 -->
    <section class="login-brand">
      <div class="login-brand__content">
        <div class="login-brand__mark">海</div>
        <p class="login-brand__eyebrow">MARITIME SILK ROAD · QUANZHOU</p>
        <h1>刺桐寻宝·泉州</h1>
        <p class="login-brand__subtitle">泉州世遗研学 · 教师端</p>
        <p class="login-brand__desc">
          这个工程只保留管理员登录、登录后的空布局和一个空白起点页。
          菜单、路由、页面、接口由你在课程任务中添加。
        </p>
        <div class="login-brand__stats">
          <div>
            <strong>3</strong>
            <span>端工程</span>
          </div>
          <div>
            <strong>1</strong>
            <span>登录入口</span>
          </div>
          <div>
            <strong>0</strong>
            <span>预制业务页</span>
          </div>
        </div>
      </div>
      <div class="login-brand__ring login-brand__ring--one" />
      <div class="login-brand__ring login-brand__ring--two" />
      <div class="login-brand__wave" />
    </section>

    <!-- 登录区：表单校验、记住用户名、提交按钮 -->
    <section class="login-panel">
      <div class="login-card">
        <div class="login-card__head">
          <span class="login-card__badge">教师端</span>
          <h2>登录教师端</h2>
          <p>使用管理员账号进入内容管理系统</p>
        </div>

        <el-form ref="formRef" :model="form" :rules="rules" label-position="top" size="large" @submit.prevent="submit">
          <el-form-item label="用户名" prop="username">
            <el-input
              v-model.trim="form.username"
              placeholder="请输入用户名"
              autocomplete="username"
              :prefix-icon="User"
              clearable
            />
          </el-form-item>
          <el-form-item label="密码" prop="password">
            <el-input
              v-model="form.password"
              type="password"
              placeholder="请输入密码"
              autocomplete="current-password"
              :prefix-icon="Lock"
              show-password
              @keyup.enter="submit"
            />
          </el-form-item>

          <div class="login-card__options">
            <el-checkbox v-model="remember">记住用户名</el-checkbox>
            <span class="login-card__hint">账号由 create_admin.py 创建</span>
          </div>

      <el-button class="login-card__submit" type="primary" size="large" :loading="submitting" :disabled="submitting" @click="submit">
            登录
          </el-button>
        </el-form>

        <!-- 安全提醒：默认账号只用于课程开发 -->
        <el-alert
          class="login-card__notice"
          title="默认账号仅用于课程开发，首次登录后请及时修改密码。"
          type="warning"
          :closable="false"
          show-icon
        />
      </div>
      <p class="login-footer">当前为课程初始项目 · 业务功能由你实现</p>
    </section>
  </div>
</template>

<script setup>
// ---------- 依赖 ----------
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Lock, User } from '@element-plus/icons-vue'
import { useAuthStore } from '../../stores/auth'

// “记住用户名”单独一个键：它和登录态无关，退出登录后仍应保留。
const REMEMBER_KEY = 'haisi_starter_admin_remember_username'

const router = useRouter()
const route = useRoute()
const auth = useAuthStore()

// ---------- 状态 ----------
const formRef = ref(null)
const submitting = ref(false)
const remember = ref(Boolean(localStorage.getItem(REMEMBER_KEY)))
const form = reactive({
  username: localStorage.getItem(REMEMBER_KEY) || '',
  password: ''
})

const rules = {
  username: [{ required: true, message: '请输入用户名', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }]
}

// ---------- 方法 ----------
/**
 * 计算登录成功后要去的位置。
 * 只接受站内绝对路径：挡掉 //example.com 这类协议相对地址，避免登录后被带去外站；
 * 也挡掉 /login 自身，避免跳回登录页形成循环。其余情况一律回 /welcome。
 * @returns {string} 可直接传给 router.replace 的路径
 */
function resolveRedirect() {
  const redirect = route.query.redirect
  if (
    typeof redirect === 'string' &&
    redirect.startsWith('/') &&
    !redirect.startsWith('//') &&
    !redirect.startsWith('/login')
  ) {
    return redirect
  }
  return '/welcome'
}

/**
 * 提交登录。
 * 流程：表单校验 → auth store 登录 → 按“记住用户名”写/删缓存 → 跳转。
 * 401 由本页提示“用户名或密码错误”；其他失败 request.js 已弹过，不再重复提示。
 * submitting 同时防止回车和点击触发两次请求。
 */
async function submit() {
  if (submitting.value) return
  try {
    await formRef.value.validate()
  } catch {
    return
  }

  submitting.value = true
  try {
    await auth.login({ username: form.username, password: form.password })
    // 只记用户名，密码任何时候都不落盘。
    if (remember.value) {
      localStorage.setItem(REMEMBER_KEY, form.username)
    } else {
      localStorage.removeItem(REMEMBER_KEY)
    }
    ElMessage.success('登录成功')
    await router.replace(resolveRedirect())
  } catch (error) {
    if (error.code === 401) {
      ElMessage.error(error.message || '用户名或密码错误')
    }
  } finally {
    submitting.value = false
  }
}
</script>

<style scoped>
.login-page {
  display: flex;
  min-height: 100vh;
  background: var(--color-paper);
}

.login-brand {
  position: relative;
  display: flex;
  flex: 1 1 54%;
  align-items: center;
  min-height: 100vh;
  padding: 64px 72px;
  overflow: hidden;
  color: #f3f7f8;
  background:
    radial-gradient(circle at 16% 18%, rgba(42, 157, 143, 0.34), transparent 36%),
    radial-gradient(circle at 84% 78%, rgba(231, 111, 81, 0.2), transparent 34%),
    linear-gradient(140deg, #0b3c5d 0%, #082e47 62%, #062638 100%);
}

.login-brand__content {
  position: relative;
  z-index: 2;
  max-width: 560px;
}

.login-brand__mark {
  display: grid;
  width: 58px;
  height: 58px;
  margin-bottom: 30px;
  place-items: center;
  border: 1px solid rgba(255, 255, 255, 0.24);
  border-radius: 16px;
  font-family: "Songti SC", "STSong", "SimSun", serif;
  font-size: 30px;
  background: linear-gradient(135deg, #e76f51, #c9563c);
  box-shadow: 0 18px 42px rgba(0, 0, 0, 0.24);
}

.login-brand__eyebrow {
  margin-bottom: 14px;
  color: rgba(191, 228, 220, 0.72);
  font-size: 11px;
  letter-spacing: 3px;
}

.login-brand h1 {
  font-family: "Songti SC", "STSong", "SimSun", serif;
  font-size: 48px;
  font-weight: 600;
  letter-spacing: 3px;
  line-height: 1.2;
}

.login-brand__subtitle {
  margin-top: 14px;
  color: rgba(243, 247, 248, 0.82);
  font-size: 17px;
  letter-spacing: 1px;
}

.login-brand__desc {
  max-width: 460px;
  margin-top: 26px;
  color: rgba(219, 232, 236, 0.62);
  font-size: 14px;
  line-height: 2;
}

.login-brand__stats {
  display: flex;
  gap: 46px;
  margin-top: 54px;
  padding-top: 26px;
  border-top: 1px solid rgba(255, 255, 255, 0.12);
}

.login-brand__stats strong {
  display: block;
  color: #fff;
  font-size: 26px;
  font-weight: 600;
}

.login-brand__stats span {
  display: block;
  margin-top: 5px;
  color: rgba(219, 232, 236, 0.52);
  font-size: 12px;
}

.login-brand__ring {
  position: absolute;
  border: 1px solid rgba(255, 255, 255, 0.08);
  border-radius: 50%;
}

.login-brand__ring--one {
  top: -140px;
  right: -120px;
  width: 440px;
  height: 440px;
}

.login-brand__ring--two {
  right: 80px;
  bottom: -220px;
  width: 520px;
  height: 520px;
}

.login-brand__wave {
  position: absolute;
  right: -80px;
  bottom: 40px;
  width: 420px;
  height: 120px;
  border-top: 1px solid rgba(42, 157, 143, 0.35);
  border-radius: 50%;
  transform: rotate(-8deg);
}

.login-brand__wave::after {
  position: absolute;
  top: 26px;
  left: 20px;
  width: 380px;
  height: 100px;
  border-top: 1px solid rgba(42, 157, 143, 0.18);
  border-radius: 50%;
  content: "";
}

.login-panel {
  display: flex;
  flex: 1 1 46%;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 48px;
}

.login-card {
  width: 420px;
  padding: 38px 40px 30px;
  border: 1px solid rgba(229, 224, 213, 0.9);
  border-radius: 18px;
  background: #fff;
  box-shadow: 0 22px 60px rgba(11, 60, 93, 0.1);
}

.login-card__head {
  margin-bottom: 28px;
}

.login-card__badge {
  display: inline-block;
  padding: 4px 10px;
  margin-bottom: 14px;
  border-radius: 20px;
  color: #1f7c72;
  font-size: 11px;
  background: #e8f5f2;
}

.login-card__head h2 {
  color: var(--color-primary);
  font-family: "Songti SC", "STSong", "SimSun", serif;
  font-size: 27px;
  font-weight: 600;
}

.login-card__head p {
  margin-top: 8px;
  color: var(--color-muted);
  font-size: 13px;
}

.login-card__options {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin: 2px 0 22px;
}

.login-card__hint {
  color: #9aa3aa;
  font-size: 11px;
}

.login-card__submit {
  width: 100%;
  height: 44px;
  font-size: 15px;
  letter-spacing: 6px;
}

.login-card__notice {
  margin-top: 24px;
}

.login-footer {
  margin-top: 24px;
  color: #98a1a8;
  font-size: 11px;
}
</style>
