/**
 * 管理端与用户端共用的接口路径常量；服务端按同一路径提供接口，不导入本包。
 *
 * 这里的值都是后端 /api 前缀之后的相对路径：管理端 request.js 以 /api 为 baseURL，
 * 用户端 request.js 也按同样约定拼接。新增接口时在这里加常量，两端引用同一个名字；
 * 不要修改已有常量的含义。
 */
export const API = {
  // GET /api/health：健康检查。管理端起点页（WelcomeView）与用户端起点页均用它探测后端与数据库状态。
  health: '/health',
  // POST /api/admin/login：管理员登录并获取 JWT。使用端：管理端 src/api/index.js 的登录请求。
  adminLogin: '/admin/login',
  // GET /api/admin/me：取当前登录管理员。使用端：管理端 src/api/index.js，用于校验登录态与读取账号信息。
  adminMe: '/admin/me',
  // POST /api/admin/logout：退出登录。使用端：管理端 src/api/index.js 的退出请求。
  adminLogout: '/admin/logout',
  // PUT /api/admin/me/password：修改当前管理员密码。使用端：管理端 src/api/index.js 的改密请求。
  adminPassword: '/admin/me/password'
}
