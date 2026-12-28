<!--
  AdminLayout.vue：登录后的整体外壳。

  职责：侧边栏（品牌、菜单、收起）、顶栏（面包屑、刷新、账号菜单）、内容出口，
  以及修改密码弹窗与退出登录。
  依赖：router 的 /welcome 与后续子路由、stores/auth.js、Element Plus 菜单/弹窗/表单、样式变量。
  被谁依赖：router/index.js 把它挂到 / 路由上，所有 requiresAuth 的子页面都渲染在它的 router-view 里。

  扩展注意：新页面的菜单加在 script 里的 menuItems（当前为空数组），
  path 写路由完整地址；菜单为空时侧栏会显示提示，加了第一项自动消失。
  这里只放全站复用的壳，页面自己的内容放 views/ 下的组件。
-->
<template>
  <!-- 整体布局：左侧栏 + 右侧内容区 -->
  <div class="admin-shell">
    <aside class="admin-sidebar" :class="{ 'is-collapsed': collapsed }">
      <!-- 品牌区：收起时只留方形标记 -->
      <div class="admin-brand">
        <span class="brand-mark">刺</span>
        <div v-show="!collapsed" class="brand-text">
          <strong>刺桐寻宝·泉州</strong>
          <span>教师端</span>
        </div>
      </div>

      <!-- 空菜单提示：只在没有菜单项且侧栏展开时出现，无需手动删除 -->
      <div v-if="menuItems.length === 0 && !collapsed" class="menu-empty">
        菜单还没有。<br />
        在 <code>menuItems</code> 中添加第一项。
      </div>

      <!-- 导航菜单：router 模式，index 即跳转地址；default-active 跟随当前路径高亮 -->
      <el-menu
        class="admin-menu"
        :default-active="route.path"
        :collapse="collapsed"
        :collapse-transition="false"
        router
      >
        <el-menu-item v-for="item in menuItems" :key="item.path" :index="item.path">
          <el-icon><component :is="item.icon" /></el-icon>
          <template #title>{{ item.title }}</template>
        </el-menu-item>
      </el-menu>

      <!-- 侧栏底部：展开/收起开关 -->
      <div class="admin-sidebar__foot">
        <button
          class="sidebar-toggle"
          type="button"
          :aria-label="collapsed ? '展开菜单' : '收起菜单'"
          @click="collapsed = !collapsed"
        >
          <el-icon><component :is="collapsed ? Expand : Fold" /></el-icon>
          <span v-show="!collapsed">收起菜单</span>
        </button>
      </div>
    </aside>

    <div class="admin-main">
      <!-- 窄屏提示：由全局样式控制在 1279px 以下才显示 -->
      <div class="desktop-tip">管理端建议在 1280px 及以上宽度的桌面浏览器使用。</div>

      <!-- 顶栏：左侧菜单开关与面包屑，右侧刷新与账号下拉 -->
      <header class="admin-topbar">
        <div class="topbar-left">
          <button class="topbar-icon-button" type="button" aria-label="切换菜单" @click="collapsed = !collapsed">
            <el-icon><component :is="collapsed ? Expand : Fold" /></el-icon>
          </button>
          <el-breadcrumb separator="/">
            <el-breadcrumb-item :to="{ path: '/welcome' }">工作台</el-breadcrumb-item>
            <el-breadcrumb-item v-if="route.path !== '/welcome'">{{ route.meta.title || '页面' }}</el-breadcrumb-item>
          </el-breadcrumb>
        </div>

        <div class="topbar-right">
          <el-tooltip content="刷新页面" placement="bottom">
            <button class="topbar-icon-button" type="button" aria-label="刷新页面" @click="refreshPage">
              <el-icon><Refresh /></el-icon>
            </button>
          </el-tooltip>

          <!-- 账号菜单：改密与退出都走 handleCommand 分发 -->
          <el-dropdown trigger="click" @command="handleCommand">
            <div class="admin-user-trigger" tabindex="0">
              <span class="admin-avatar">{{ avatarText }}</span>
              <span>
                <span class="admin-user-name">{{ auth.displayName }}</span>
                <span class="admin-user-account">{{ auth.admin?.username || '-' }}</span>
              </span>
              <el-icon><ArrowDown /></el-icon>
            </div>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item command="password">
                  <el-icon><Lock /></el-icon>
                  修改密码
                </el-dropdown-item>
                <el-dropdown-item command="logout" divided>
                  <el-icon><SwitchButton /></el-icon>
                  退出登录
                </el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
      </header>

      <!-- 内容出口：views/ 下的页面在这里渲染 -->
      <main class="admin-content">
        <router-view />
      </main>
    </div>

    <!-- 修改密码弹窗：成功后前端清会话并回登录页（JWT 不会自动失效） -->
    <el-dialog
      v-model="passwordVisible"
      title="修改密码"
      width="460px"
      :close-on-click-modal="false"
      @closed="resetPasswordForm"
    >
      <el-alert
        class="password-alert"
        title="修改成功后需要重新登录，当前登录状态将立即清除。"
        type="warning"
        :closable="false"
        show-icon
      />
      <el-form ref="passwordFormRef" :model="passwordForm" :rules="passwordRules" label-width="92px">
        <el-form-item label="当前密码" prop="current_password">
          <el-input v-model="passwordForm.current_password" type="password" show-password autocomplete="current-password" />
        </el-form-item>
        <el-form-item label="新密码" prop="new_password">
          <el-input v-model="passwordForm.new_password" type="password" show-password autocomplete="new-password" />
        </el-form-item>
        <el-form-item label="确认新密码" prop="confirm_password">
          <el-input v-model="passwordForm.confirm_password" type="password" show-password autocomplete="new-password" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="passwordVisible = false">取消</el-button>
        <el-button type="primary" :loading="passwordSubmitting" :disabled="passwordSubmitting" @click="submitPassword">确认修改</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
// ---------- 依赖 ----------
import { computed, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  ArrowDown,
  ChatDotRound,
  EditPen,
  Expand,
  Flag,
  Fold,
  Location,
  Lock,
  Odometer,
  Refresh,
  Reading,
  Stamp,
  SwitchButton,
  User
} from '@element-plus/icons-vue'
import { useAuthStore } from '../stores/auth'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

// ---------- 状态 ----------
const collapsed = ref(false)
// 头像只取展示名首字，名字为空时用“管”兜底，不额外请求后端。
const avatarText = computed(() => (auth.displayName || '管').slice(0, 1))

/**
 * 侧栏菜单项。当前是空数组，这是脚手架留给你的第一个扩展点：
 * 加一项需要 path（与 router 里的完整地址一致）、title、icon。
 * icon 是组件对象。menuItems 现在是普通数组，包不包都不代理；将来改成 ref/reactive 时才需要 markRaw。
 */
const menuItems = [
  { path: '/welcome', title: '工作台', icon: Odometer },
  { path: '/spots', title: '点位管理', icon: Location },
  { path: '/guides', title: '讲解词', icon: Reading },
  { path: '/users', title: '学生管理', icon: User },
  { path: '/checkins', title: '盖章记录', icon: Stamp },
  { path: '/ai-logs', title: 'AI 记录', icon: ChatDotRound },
  { path: '/tasks', title: '小组任务', icon: Flag },
  { path: '/notes', title: '研学笔记', icon: EditPen }
]

// ---------- 顶栏交互 ----------
function refreshPage() {
  window.location.reload()
}

/**
 * 账号下拉的命令分发。
 * @param {'password'|'logout'} command el-dropdown 抛出的命令名
 */
function handleCommand(command) {
  if (command === 'password') {
    passwordVisible.value = true
    return
  }
  if (command === 'logout') confirmLogout()
}

/**
 * 退出登录：先二次确认，再让 store 通知后端并清本地态。
 * 取消时 ElMessageBox 会 reject，这里直接 return，不当作错误处理。
 */
async function confirmLogout() {
  try {
    await ElMessageBox.confirm('退出后需要重新输入用户名和密码，确定退出登录吗？', '退出登录', {
      type: 'warning',
      confirmButtonText: '退出登录',
      cancelButtonText: '取消'
    })
  } catch {
    return
  }
  await auth.logout()
  router.replace({ name: 'login' })
}

// ---------- 修改密码表单 ----------
const passwordVisible = ref(false)
const passwordSubmitting = ref(false)
const passwordFormRef = ref(null)
const passwordForm = reactive({
  current_password: '',
  new_password: '',
  confirm_password: ''
})

/**
 * 新密码校验：后端要求 8-64 位且含字母和数字；前端额外拒绝空白与同旧密码。
 * 校验放在前端是为了在提交前给反馈，后端仍会再判一次，不能只依赖这里。
 * @param {object} rule Element Plus 校验规则
 * @param {string} value 输入值
 * @param {(error?: Error) => void} callback 校验结果回调
 */
function validateNewPassword(rule, value, callback) {
  if (!value) {
    callback(new Error('请输入新密码'))
    return
  }
  if (!/^(?=.*[A-Za-z])(?=.*\d)\S{8,64}$/.test(value)) {
    callback(new Error('新密码需 8-64 位，且至少包含字母和数字'))
    return
  }
  if (value === passwordForm.current_password) {
    callback(new Error('新密码不能与当前密码相同'))
    return
  }
  // 改新密码后，已填过的确认框要重新比对，否则会残留上一次的错误提示。
  if (passwordForm.confirm_password) {
    passwordFormRef.value?.validateField('confirm_password').catch(() => {})
  }
  callback()
}

/**
 * 确认密码校验：只负责“非空 + 与新密码一致”。
 * @param {object} rule Element Plus 校验规则
 * @param {string} value 输入值
 * @param {(error?: Error) => void} callback 校验结果回调
 */
function validateConfirmPassword(rule, value, callback) {
  if (!value) {
    callback(new Error('请再次输入新密码'))
  } else if (value !== passwordForm.new_password) {
    callback(new Error('两次输入的新密码不一致'))
  } else {
    callback()
  }
}

const passwordRules = {
  current_password: [{ required: true, message: '请输入当前密码', trigger: 'blur' }],
  new_password: [{ required: true, validator: validateNewPassword, trigger: 'blur' }],
  confirm_password: [{ required: true, validator: validateConfirmPassword, trigger: 'blur' }]
}

// 弹窗关闭后重置，避免下次打开还带着上次的输入和红色校验提示。
function resetPasswordForm() {
  passwordForm.current_password = ''
  passwordForm.new_password = ''
  passwordForm.confirm_password = ''
  passwordFormRef.value?.clearValidate()
}

/**
 * 提交修改密码。
 * 校验不通过就停在弹窗里；成功后 store 会清会话，这里只负责关弹窗、提示、回登录页。
 * 请求失败的提示已由 request.js 统一弹出，所以只做 loading 复位。
 */
async function submitPassword() {
  if (passwordSubmitting.value) return
  try {
    await passwordFormRef.value.validate()
  } catch {
    return
  }
  passwordSubmitting.value = true
  try {
    await auth.changePassword({
      current_password: passwordForm.current_password,
      new_password: passwordForm.new_password
    })
    passwordVisible.value = false
    ElMessage.success('密码已修改，请使用新密码重新登录')
    router.replace({ name: 'login' })
  } catch {
    // 请求失败的提示已由 request.js 统一弹出，这里接住拒绝以防控制台出现未捕获 Promise 异常。
  } finally {
    passwordSubmitting.value = false
  }
}
</script>

<style scoped>
.menu-empty {
  margin: 12px 16px;
  padding: 12px;
  border: 1px dashed var(--color-border);
  border-radius: var(--radius-sm);
  color: var(--color-muted);
  font-size: 12px;
  line-height: 1.7;
}

.menu-empty code {
  color: var(--color-primary);
}

.password-alert {
  margin-bottom: 18px;
}
</style>
