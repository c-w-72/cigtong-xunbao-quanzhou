/**
 * 研学小测成绩的本地学习档案（localStorage）。
 *
 * 设计：不新增数据库表、不提交后端——只记录这台设备的最佳成绩、完成轮数、
 * 累计答对题数与每个点位的最好成绩，用于护照页生成「研学通关证书」。
 * 保存失败（隐私模式/配额）静默降级，不影响答题本身。
 */
const KEY = 'haisi_quiz_stats_v1'

function emptyStats() {
  return { attempts: 0, bestCorrect: 0, bestTotal: 3, totalCorrect: 0, spots: {} }
}

export function readQuizStats() {
  try {
    if (typeof localStorage === 'undefined') return emptyStats()
    const raw = localStorage.getItem(KEY)
    if (!raw) return emptyStats()
    const parsed = JSON.parse(raw)
    if (!parsed || typeof parsed !== 'object') return emptyStats()
    return {
      attempts: Number(parsed.attempts) || 0,
      bestCorrect: Number(parsed.bestCorrect) || 0,
      bestTotal: Number(parsed.bestTotal) || 3,
      totalCorrect: Number(parsed.totalCorrect) || 0,
      spots: parsed.spots && typeof parsed.spots === 'object' ? parsed.spots : {}
    }
  } catch (error) {
    return emptyStats()
  }
}

/**
 * 记录一轮已完成的小测。
 * @param {{spotId:number|string, spotName:string, correct:number, total:number}} result
 */
export function recordQuizAttempt({ spotId, spotName, correct, total }) {
  const stats = readQuizStats()
  const safeTotal = Math.max(1, Number(total) || 3)
  const safeCorrect = Math.min(safeTotal, Math.max(0, Number(correct) || 0))
  stats.attempts += 1
  stats.totalCorrect += safeCorrect
  if (safeCorrect > stats.bestCorrect || (safeCorrect === stats.bestCorrect && safeTotal > stats.bestTotal)) {
    stats.bestCorrect = safeCorrect
    stats.bestTotal = safeTotal
  }
  const key = String(spotId || '')
  if (key) {
    const prev = stats.spots[key] || { name: spotName || '', bestCorrect: 0, total: safeTotal, attempts: 0 }
    const bestCorrect = Math.max(Number(prev.bestCorrect) || 0, safeCorrect)
    stats.spots[key] = {
      name: spotName || prev.name || '',
      bestCorrect,
      total: bestCorrect > (Number(prev.bestCorrect) || 0) ? safeTotal : Number(prev.total) || safeTotal,
      attempts: (Number(prev.attempts) || 0) + 1
    }
  }
  try {
    localStorage.setItem(KEY, JSON.stringify(stats))
  } catch (error) {
    // 本地存储不可用时只影响证书里的成绩展示
  }
  return stats
}

export function quizSummaryText(stats) {
  const current = stats || readQuizStats()
  if (!current.attempts) return '尚未完成研学小测'
  return `小测最佳 ${current.bestCorrect}/${current.bestTotal} · 已挑战 ${current.attempts} 轮`
}
