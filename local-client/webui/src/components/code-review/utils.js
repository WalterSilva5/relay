export const RECENT_REPOS_KEY = 'relay.codeReview.recentRepos'

export const CODE_REVIEW_LENSES = [
  { value: 'default', label: 'Padrão' },
  { value: 'security', label: 'Segurança' },
  { value: 'performance', label: 'Desempenho' },
  { value: 'tests', label: 'Testes' },
  { value: 'architecture', label: 'Arquitetura' },
]

export function errorMessage(e) {
  const detail = e?.response?.data?.detail
  if (detail && typeof detail === 'object') {
    if (detail.message) return String(detail.message)
    try { return JSON.stringify(detail) } catch { return String(e?.message || e) }
  }
  if (detail) return String(detail)
  return String(e?.message || e)
}

export function loadRecentRepos() {
  try {
    const data = JSON.parse(localStorage.getItem(RECENT_REPOS_KEY) || '[]')
    return Array.isArray(data)
      ? data.filter((x) => typeof x === 'string' && x.trim()).slice(0, 8)
      : []
  } catch {
    return []
  }
}

export function rememberRecentRepo(repo) {
  const value = (repo || '').trim()
  if (!value) return loadRecentRepos()
  const next = [value, ...loadRecentRepos().filter((x) => x !== value)].slice(0, 8)
  try { localStorage.setItem(RECENT_REPOS_KEY, JSON.stringify(next)) } catch {}
  return next
}

export function formatDateTime(value) {
  if (!value) return ''
  const d = new Date(value)
  return Number.isNaN(d.getTime()) ? String(value) : d.toLocaleString()
}

export function shortSha(value) {
  if (!value) return ''
  return String(value).slice(0, 7)
}

export function fileStatusMeta(status) {
  const s = String(status || '').toUpperCase()
  if (s.startsWith('A')) return { letter: 'A', variant: 'success' }
  if (s.startsWith('D')) return { letter: 'D', variant: 'danger' }
  if (s.startsWith('R')) return { letter: 'R', variant: 'warning' }
  if (s.startsWith('M')) return { letter: 'M', variant: 'info' }
  return { letter: s || '?', variant: 'neutral' }
}

export function verdictVariant(verdict) {
  const v = String(verdict || '').toUpperCase()
  if (!v) return 'neutral'
  if (/(REJECT|BLOCK|CRIT|FAIL|ERROR|REJEIT)/.test(v)) return 'danger'
  if (/(APPROV|PASS|OK|APROV|LGTM|CLEAN)/.test(v)) return 'success'
  if (/(WARN|ATTENTION|SUGEST|REVIEW|REVIS)/.test(v)) return 'warning'
  if (/(INFO|NOTE|COMMENT)/.test(v)) return 'info'
  return 'info'
}

export function findingVariant(severity) {
  const s = String(severity || '').toUpperCase()
  if (s === 'HIGH' || s === 'CRITICAL') return 'danger'
  if (s === 'MEDIUM') return 'warning'
  if (s === 'LOW') return 'info'
  return 'neutral'
}

export function riskVariant(severity) {
  const s = String(severity || '').toLowerCase()
  if (s === 'danger') return 'danger'
  if (s === 'warning') return 'warning'
  if (s === 'info') return 'info'
  return 'neutral'
}

export function asId(value) {
  if (value === '' || value == null || value === 'none') return null
  const n = Number(value)
  return Number.isFinite(n) ? n : value
}

export function normSide(side) {
  const s = String(side || '').toLowerCase()
  if (s === 'old' || s === 'left' || s === 'deletion' || s === 'del') return 'old'
  return 'new'
}

export function deltaState(file, delta) {
  if (!delta || !file) return ''
  const map = delta.deltaByPath || {}
  const byPath = map[file.path] ?? (file.oldPath ? map[file.oldPath] : undefined)
  if (typeof byPath === 'string' && byPath) return byPath
  if (Array.isArray(delta.changedPaths) && delta.changedPaths.includes(file.path)) return 'changed'
  if (Array.isArray(delta.addedPaths) && delta.addedPaths.includes(file.path)) return 'added'
  if (Array.isArray(delta.removedPaths) && delta.removedPaths.includes(file.path)) return 'removed'
  if (Array.isArray(delta.unchangedPaths) && delta.unchangedPaths.includes(file.path)) return 'unchanged'
  return ''
}
