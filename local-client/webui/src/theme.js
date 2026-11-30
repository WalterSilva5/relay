// Preferência de tema: 'light' | 'dark' | 'system'.
// 'system' segue o SO via matchMedia e reage a trocas em tempo real.
// O padrão continua 'dark' (tema Polymarket Desk).
const STORAGE_KEY = 'relay-theme'
const VALID = ['light', 'dark', 'system']

function normalize(value) {
  return VALID.includes(value) ? value : 'dark'
}

export function getTheme() {
  try {
    return normalize(localStorage.getItem(STORAGE_KEY))
  } catch {
    return 'dark'
  }
}

export function getSystemTheme() {
  try {
    if (typeof window !== 'undefined' && window.matchMedia) {
      return window.matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark'
    }
  } catch {
    /* sem matchMedia: cai no dark */
  }
  return 'dark'
}

export function resolveTheme(pref) {
  const p = normalize(pref ?? getTheme())
  return p === 'system' ? getSystemTheme() : p
}

export function getEffectiveTheme() {
  if (typeof document !== 'undefined') {
    const applied = document.documentElement.getAttribute('data-theme')
    if (applied === 'light' || applied === 'dark') return applied
  }
  return resolveTheme()
}

let systemListenerAttached = false

function ensureSystemListener() {
  if (systemListenerAttached) return
  try {
    const mq = window.matchMedia('(prefers-color-scheme: light)')
    const onChange = () => {
      if (getTheme() === 'system') {
        document.documentElement.setAttribute('data-theme', getSystemTheme())
      }
    }
    if (typeof mq.addEventListener === 'function') mq.addEventListener('change', onChange)
    else if (typeof mq.addListener === 'function') mq.addListener(onChange)
    systemListenerAttached = true
  } catch {
    /* matchMedia indisponível */
  }
}

export function applyTheme(theme) {
  const pref = normalize(theme)
  try {
    localStorage.setItem(STORAGE_KEY, pref)
  } catch {
    /* modo privado */
  }
  if (typeof document !== 'undefined') {
    document.documentElement.setAttribute('data-theme', resolveTheme(pref))
  }
  if (pref === 'system') ensureSystemListener()
  try {
    window.dispatchEvent(new CustomEvent('relay-theme-change', { detail: pref }))
  } catch {
    /* sem window */
  }
  return pref
}

const ORDER = ['dark', 'light', 'system']

export function toggleTheme() {
  const next = ORDER[(ORDER.indexOf(getTheme()) + 1) % ORDER.length]
  applyTheme(next)
  return next
}

export const THEME_OPTIONS = ORDER
