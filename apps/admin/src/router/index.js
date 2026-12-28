/**
 * 管理端路由表与全局守卫。
 *
 * 职责：声明登录页、后台布局下的页面、403/404，并统一处理标题、登录校验与首次资料拉取。
 * 依赖：vue-router、stores/auth.js、layouts/AdminLayout.vue 以及 views 下的页面组件。
 * 被谁依赖：main.js 注册；AdminLayout 的菜单通过 path 与这里对应。
 *
 * 扩展注意：业务页面加在 AdminLayout 的 children 里，path 不以 / 开头；
 * 菜单项的 path 要写完整地址（含父级的 /），且 meta.title 会显示在面包屑与标签页标题上。
 */
import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import AdminLayout from '../layouts/AdminLayout.vue'

const routes = [
  {
    path: '/login',
    name: 'login',
    component: () => import('../views/login/LoginView.vue'),
    meta: { title: '登录', public: true }
  },
  {
    // 登录后的统一外壳；子路由在这里追加，守卫用 matched 一并读取父级的 requiresAuth。
    path: '/',
    component: AdminLayout,
    redirect: '/welcome',
    meta: { requiresAuth: true },
    children: [
      {
        path: 'welcome',
        name: 'welcome',
        component: () => import('../views/welcome/WelcomeView.vue'),
        meta: { title: '工作台', requiresAuth: true }
      },
      {
        path: 'spots',
        name: 'spots',
        component: () => import('../views/spots/SpotsView.vue'),
        meta: { title: '点位管理', requiresAuth: true }
      },
      {
        path: 'guides',
        name: 'guides',
        component: () => import('../views/guides/GuidesView.vue'),
        meta: { title: '讲解词', requiresAuth: true }
      },
      {
        path: 'users',
        name: 'users',
        component: () => import('../views/users/UsersView.vue'),
        meta: { title: '学生管理', requiresAuth: true }
      },
      {
        path: 'checkins',
        name: 'checkins',
        component: () => import('../views/checkins/CheckinsView.vue'),
        meta: { title: '盖章记录', requiresAuth: true }
      },
      {
        path: 'ai-logs',
        name: 'ai-logs',
        component: () => import('../views/ai/AiLogsView.vue'),
        meta: { title: 'AI 记录', requiresAuth: true }
      },
      {
        path: 'tasks',
        name: 'tasks',
        component: () => import('../views/tasks/TasksView.vue'),
        meta: { title: '小组任务', requiresAuth: true }
      },
      {
        path: 'notes',
        name: 'notes',
        component: () => import('../views/notes/NotesView.vue'),
        meta: { title: '研学笔记', requiresAuth: true }
      }
    ]
  },
  {
    path: '/403',
    name: 'forbidden',
    component: () => import('../views/error/403.vue'),
    meta: { title: '无权限', requiresAuth: true }
  },
  {
    path: '/404',
    name: 'not-found',
    component: () => import('../views/error/404.vue'),
    meta: { title: '页面不存在', public: true }
  },
  {
    // 兜底路由必须放最后，否则会盖住前面所有路径。
    path: '/:pathMatch(.*)*',
    redirect: '/404'
  }
]

const router = createRouter({
  // history 模式地址干净，但部署时静态服务器要把未知路径回退到 index.html。
  history: createWebHistory(),
  routes,
  scrollBehavior: () => ({ top: 0 })
})

/**
 * 全局前置守卫：写标题、挡未登录、首次进入时校验 token。
 * 返回值约定与 vue-router 一致：true 表示放行，返回路由对象表示改道。
 * @param {import('vue-router').RouteLocationNormalized} to 目标路由
 * @returns {Promise<boolean|object>}
 */
router.beforeEach(async (to) => {
  const auth = useAuthStore()
  const appTitle = import.meta.env.VITE_APP_TITLE || '刺桐寻宝·泉州 教师端'
  document.title = to.meta.title ? `${to.meta.title} · ${appTitle}` : appTitle

  // 公开页直接放行；但已登录还去登录页没有意义，送回起点页。
  if (to.meta.public) {
    if (to.name === 'login' && auth.token) return { name: 'welcome' }
    return true
  }

  // 用 matched 而不是 to.meta：父级 AdminLayout 上的 requiresAuth 要能被所有子路由继承。
  const requiresAuth = to.matched.some((record) => record.meta.requiresAuth)
  if (!requiresAuth) return true

  // 只判断有没有 token，不在这里验签；空 token 直接去登录并记住原地址。
  if (!auth.token) {
    return { name: 'login', query: { redirect: to.fullPath } }
  }

  // initialized 只在内存里，刷新后会重置，因此每次刷新只多一次 /admin/me；
  // 校验失败（token 过期、账号停用或请求失败）时清掉本地态再回登录页。
  if (!auth.initialized) {
    try {
      await auth.fetchMe()
    } catch {
      auth.clearAuth()
      return { name: 'login', query: { redirect: to.fullPath } }
    }
  }

  return true
})

export default router
