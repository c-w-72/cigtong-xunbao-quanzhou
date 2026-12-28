/** PWA 安装提示与更新辅助（生产环境注册 SW 后可用；开发环境安全降级）。 */

export function getPwaState() {
  if (typeof window === 'undefined') {
    return { installAvailable: false, updateReady: false, standalone: false }
  }
  const standalone =
    Boolean(window.matchMedia && window.matchMedia('(display-mode: standalone)').matches) ||
    window.navigator.standalone === true
  return {
    installAvailable: Boolean(window.__haisiInstallPrompt),
    updateReady: Boolean(window.__haisiUpdateReady),
    standalone
  }
}

export async function promptPwaInstall() {
  const promptEvent = typeof window !== 'undefined' ? window.__haisiInstallPrompt : null
  if (!promptEvent) return 'unavailable'
  try {
    promptEvent.prompt()
    const choice = await promptEvent.userChoice
    window.__haisiInstallPrompt = null
    return choice?.outcome || 'dismissed'
  } catch {
    return 'unavailable'
  }
}

export function applyPwaUpdate() {
  if (typeof window !== 'undefined' && window.__haisiWaitingWorker) {
    window.__haisiWaitingWorker.postMessage({ type: 'SKIP_WAITING' })
  }
}
