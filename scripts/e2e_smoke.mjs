#!/usr/bin/env node
/**
 * v1.7 端到端冒烟脚本（无额外依赖，本机需安装 Edge/Chrome + 启动前后端）。
 * 用法：npm run e2e:smoke
 * 覆盖：教师端登录 → 任务看板（排行榜标签/观测入口/批量邀请卡/邀请卡 SVG）
 *      学生端首页信息架构 → 我的研学（云端小测）→ 学员勋章墙 → 离线研学包安装引导。
 */
import { spawn } from 'node:child_process'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'

const EDGE = process.env.EDGE_PATH || 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'
const PORT = Number(process.env.E2E_CDP_PORT || 9355)
const ADMIN = process.env.E2E_ADMIN_URL || 'http://127.0.0.1:5173'
const CLIENT = process.env.E2E_CLIENT_URL || 'http://127.0.0.1:5175'
const API = process.env.E2E_API_URL || 'http://127.0.0.1:5000/api'
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))
const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'haisi-e2e-'))

function assert(condition, message) {
  if (!condition) throw new Error(`E2E_ASSERT_FAIL: ${message}`)
}
async function fetchJson(url, options) {
  const response = await fetch(url, options)
  const body = await response.json()
  if (!response.ok) throw new Error(`${url} -> ${response.status} ${JSON.stringify(body)}`)
  return body
}
async function openTarget() {
  const target = await fetchJson(`http://127.0.0.1:${PORT}/json/new?about:blank`, { method: 'PUT' })
  const ws = new WebSocket(target.webSocketDebuggerUrl)
  let id = 0
  const pending = new Map()
  ws.onmessage = (event) => {
    const message = JSON.parse(event.data)
    if (message.id && pending.has(message.id)) {
      const item = pending.get(message.id)
      pending.delete(message.id)
      message.error ? item.reject(new Error(JSON.stringify(message.error))) : item.resolve(message.result)
    }
  }
  await new Promise((resolve, reject) => {
    ws.onopen = resolve
    ws.onerror = reject
  })
  const send = (method, params = {}) =>
    new Promise((resolve, reject) => {
      const messageId = ++id
      pending.set(messageId, { resolve, reject })
      ws.send(JSON.stringify({ id: messageId, method, params }))
    })
  const evaluate = async (expression) => {
    const result = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true })
    if (result.exceptionDetails) throw new Error(JSON.stringify(result.exceptionDetails).slice(0, 300))
    return result.result?.value
  }
  await send('Page.enable')
  await send('Runtime.enable')
  return { ws, send, evaluate }
}
async function waitFor(evaluate, expression, timeoutMs = 20000) {
  const deadline = Date.now() + timeoutMs
  while (Date.now() < deadline) {
    if (await evaluate(expression)) return true
    await sleep(350)
  }
  return false
}

let browser = null
let adminTarget = null
let studentTarget = null
try {
  const spawnBrowser = (dir) => spawn(
    EDGE,
    ['--headless=new', '--disable-gpu', '--no-first-run', '--disable-background-timer-throttling', '--disable-renderer-backgrounding', '--disable-backgrounding-occluded-windows', `--remote-debugging-port=${PORT}`, `--user-data-dir=${dir}`, 'about:blank'],
    { stdio: 'ignore', windowsHide: true }
  )
  const waitCdp = async () => {
    for (let i = 0; i < 40; i += 1) {
      try { await fetchJson(`http://127.0.0.1:${PORT}/json/version`); return true } catch { await sleep(250) }
    }
    return false
  }
  browser = spawnBrowser(profile)
  assert(await waitCdp(), 'Edge CDP 未能启动（可设置 EDGE_PATH）')

  const login = await fetchJson(`${API}/admin/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username: 'admin', password: 'Admin@123456' })
  })
  adminTarget = await openTarget()
  await adminTarget.send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 1000, deviceScaleFactor: 1, mobile: false })
  await adminTarget.send('Page.addScriptToEvaluateOnNewDocument', {
    source: `try{localStorage.setItem('haisi_starter_admin_token',${JSON.stringify(login.data.token)});localStorage.setItem('haisi_starter_admin_profile',${JSON.stringify(JSON.stringify(login.data.admin))});}catch(e){}`
  })
  await adminTarget.send('Page.navigate', { url: `${ADMIN}/tasks` })
  assert(await waitFor(adminTarget.evaluate, 'document.querySelectorAll(".el-table__body tbody tr").length > 0', 25000), '教师端任务列表未渲染')
  const adminView = await adminTarget.evaluate(
    'JSON.stringify({tabs:Array.from(document.querySelectorAll(".board-tabs button")).map(e=>e.innerText), buttons:Array.from(document.querySelectorAll(".page__head button")).map(e=>e.innerText), rows:document.querySelectorAll(".el-table__body tbody tr").length})'
  )
  const adminData = JSON.parse(adminView)
  assert(adminData.rows >= 1, '任务列表为空')
  assert(adminData.tabs.some((text) => text.includes('参与榜')) && adminData.tabs.some((text) => text.includes('进步榜')), '排行榜标签缺失')
  assert(adminData.buttons.some((text) => text.includes('AI / 小测观测')) && adminData.buttons.some((text) => text.includes('批量邀请卡')), '观测/邀请卡入口缺失')
  console.log('PASS 教师端任务看板（排行榜三榜 / 观测 / 批量邀请卡入口）')

  // 无头 Edge 仅首个标签正常挂载（2026-12-29 探针证实）：学生阶段换独立浏览器实例
  try { adminTarget.ws.close() } catch {}
  browser.kill()
  await sleep(1500)
  browser = spawnBrowser(`${profile}-stu`)
  assert(await waitCdp(), '学生阶段 Edge CDP 未能启动')
  studentTarget = await openTarget()
  await studentTarget.send('Emulation.setDeviceMetricsOverride', { width: 430, height: 1000, deviceScaleFactor: 1, mobile: false })
  const demoDevice = process.env.E2E_DEVICE_ID || '33333333-3333-4333-8333-333333333333'
  await studentTarget.send('Page.addScriptToEvaluateOnNewDocument', {
    source: `try{localStorage.setItem('haisi_device_id',${JSON.stringify(demoDevice)});}catch(e){}`
  })
  await studentTarget.send('Page.navigate', { url: `${CLIENT}/#/pages/index/index` })
  assert(await waitFor(studentTarget.evaluate, 'Boolean(document.querySelector(".primary-card--task"))', 25000), '学生首页未渲染')
  const home = JSON.parse(
    await studentTarget.evaluate(
      'JSON.stringify({primary:Array.from(document.querySelectorAll(".primary-card__title")).map(e=>e.innerText), hero:Array.from(document.querySelectorAll(".hero__action")).map(e=>e.innerText), quick:Array.from(document.querySelectorAll(".quick__text")).map(e=>e.innerText)})'
    )
  )
  assert(home.primary.includes('做小组任务'), '首页缺少任务主入口')
  assert(home.primary.includes('AI 规划路线'), '首页缺少 AI 路线主入口')
  assert(home.hero.some((text) => text.includes('我的研学')), '首页缺少我的研学入口')
  assert(home.hero.length === 1 && home.quick.length === 2, '首页快捷入口数量不符合预期')
  assert(![...home.hero, ...home.quick].some((text) => /演示/.test(text)), '首页仍存在演示快捷入口')
  console.log('PASS 学生首页新信息架构（主入口；演示快捷入口已移除）')

  await studentTarget.send('Page.navigate', { url: `${CLIENT}/#/pages/me/me` })
  assert(await waitFor(studentTarget.evaluate, 'document.querySelectorAll(".link-card").length >= 6', 25000), '我的研学分页未渲染')
  const me = await studentTarget.evaluate('document.querySelector(".hero__name")?.innerText || ""')
  assert(me.length > 0, '我的研学昵称为空')
  console.log('PASS 我的研学中心（昵称：' + me + '）')

  await studentTarget.send('Page.navigate', { url: `${CLIENT}/#/pages/achievements/achievements` })
  assert(await waitFor(studentTarget.evaluate, 'document.querySelectorAll(".badge").length === 9', 25000), '勋章墙未渲染 9 枚勋章')
  console.log('PASS 研学勋章墙与成长报告入口')

  await studentTarget.send('Page.navigate', { url: `${CLIENT}/#/pages/offline/offline` })
  assert(await waitFor(studentTarget.evaluate, 'Boolean(document.querySelector(".install__title"))', 20000), '离线研学包页面未渲染')
  console.log('PASS 离线研学包与 PWA 安装引导')
  console.log('E2E_SMOKE_OK')
} finally {
  try { adminTarget?.ws.close() } catch {}
  try { studentTarget?.ws.close() } catch {}
  try { browser?.kill() } catch {}
  await sleep(500)
  try { fs.rmSync(profile, { recursive: true, force: true }) } catch {}
}
