/**
 * 离线研学包（localStorage）：缓存全部上架点位、讲解词、个人资料摘要与小组任务摘要。
 *
 * 使用场景：出发前在校园 Wi-Fi 点「更新离线包」，景区弱网/无网时首页与点位详情自动回退到缓存；
 * 打卡、AI 问答、小测等需要联网的操作仍走在线接口并给出网络错误。生产构建另配 sw.js 缓存应用外壳。
 */
import {
  fetchFavorites,
  fetchMe,
  fetchMyCheckins,
  fetchMyTasks,
  fetchSpotDetail,
  fetchSpots
} from '../api/index.js'

export const OFFLINE_KEY = 'haisi_offline_pack_v1'

function pad(value) {
  return String(value).padStart(2, '0')
}

function nowText() {
  const date = new Date()
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`
}

export function readOfflinePack() {
  try {
    if (typeof localStorage === 'undefined') return null
    const raw = localStorage.getItem(OFFLINE_KEY)
    if (!raw) return null
    const parsed = JSON.parse(raw)
    if (!parsed || parsed.version !== 1 || !Array.isArray(parsed.spots) || !parsed.details) return null
    return parsed
  } catch {
    return null
  }
}

export function offlineSummary() {
  const pack = readOfflinePack()
  if (!pack) return null
  let bytes = 0
  try {
    bytes = (localStorage.getItem(OFFLINE_KEY) || '').length
  } catch {
    bytes = 0
  }
  let guideCount = 0
  Object.values(pack.details || {}).forEach((detail) => {
    guideCount += Array.isArray(detail?.guides) ? detail.guides.length : 0
  })
  return {
    savedAt: pack.savedAt || '',
    spotCount: (pack.spots || []).length,
    guideCount,
    taskCount: (pack.tasks || []).length,
    favoriteCount: (pack.favorites || []).length,
    nickname: pack.profile?.nickname || '',
    bytes
  }
}

export function getOfflineSpots() {
  const pack = readOfflinePack()
  return pack && Array.isArray(pack.spots) ? pack.spots : []
}

export function getOfflineSpotDetail(spotId) {
  const pack = readOfflinePack()
  if (!pack || !pack.details) return null
  return pack.details[String(spotId)] || pack.details[spotId] || null
}

export function clearOfflinePack() {
  try {
    if (typeof localStorage !== 'undefined') localStorage.removeItem(OFFLINE_KEY)
  } catch {
    // ignore
  }
}

export async function buildOfflinePack(onProgress) {
  const list = await fetchSpots({ page: 1, page_size: 100 }, { showError: false })
  const spots = list.list || []
  if (!spots.length) throw new Error('暂时没有可缓存的点位，请检查网络')
  const details = {}
  for (let index = 0; index < spots.length; index += 1) {
    const spot = spots[index]
    if (typeof onProgress === 'function') onProgress(index, spots.length, spot.name)
    const detail = await fetchSpotDetail(spot.id, { showError: false })
    details[String(spot.id)] = detail
  }
  if (typeof onProgress === 'function') onProgress(spots.length, spots.length, '点位与讲解词')
  let profile = { nickname: '研学同学', checkinCount: 0 }
  try {
    const [me, mine] = await Promise.all([
      fetchMe({ showError: false }),
      fetchMyCheckins({ page_size: 100 }, { showError: false })
    ])
    profile = {
      nickname: me.nickname || '研学同学',
      checkinCount: new Set((mine.list || []).map((item) => item.spot_id)).size
    }
  } catch {
    // 个人摘要失败不影响点位/讲解词离线
  }
  let tasks = []
  try {
    const data = await fetchMyTasks({ showError: false })
    tasks = data.list || []
  } catch {
    // 任务摘要失败不阻塞
  }
  let favorites = []
  try {
    const data = await fetchFavorites({ showError: false })
    favorites = data.list || []
  } catch {
    // 收藏摘要失败不阻塞
  }
  const pack = {
    version: 1,
    savedAt: nowText(),
    spots,
    details,
    profile,
    tasks,
    favorites
  }
  try {
    if (typeof localStorage === 'undefined') throw new Error('no localStorage')
    localStorage.setItem(OFFLINE_KEY, JSON.stringify(pack))
  } catch {
    throw new Error('离线包保存失败：浏览器存储空间不足或处于隐私模式')
  }
  return pack
}
