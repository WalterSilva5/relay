// Preferência de tema: 'light' | 'dark' | 'system' | 'auto'.
// 'system' segue o SO via matchMedia e reage a trocas em tempo real.
// 'auto' alterna claro/escuro pelos horários configurados (padrão 18:00/06:00),
// sem mudar a preferência — o botão do topo continua trocando na hora.
// O padrão continua 'dark' (tema Polymarket Desk).
const STORAGE_KEY = 'relay-theme'
const AUTO_KEY = 'relay-theme-auto'
const PERIOD_KEY = 'relay-theme-auto-period'
const VALID = ['light', 'dark', 'system', 'auto']
const AUTO_DEFAULT = { darkStart: '18:00', lightStart: '06:00' }
const HHMM = /^([01]\d|2[0-3]):[0-5]\d$/

function normalize(value) {
  return VALID.includes(value) ? value : 'dark'
}

export function getAutoConfig() {
  try {
    const bruto = JSON.parse(localStorage.getItem(AUTO_KEY) || '{}')
    return {
      darkStart: HHMM.test(bruto.darkStart || '') ? bruto.darkStart : AUTO_DEFAULT.darkStart,
      lightStart: HHMM.test(bruto.lightStart || '') ? bruto.lightStart : AUTO_DEFAULT.lightStart,
    }
  } catch {
    return { ...AUTO_DEFAULT }
  }
}

export function setAutoConfig(cfg) {
  const atual = getAutoConfig()
  const novo = {
    darkStart: HHMM.test(cfg?.darkStart || '') ? cfg.darkStart : atual.darkStart,
    lightStart: HHMM.test(cfg?.lightStart || '') ? cfg.lightStart : atual.lightStart,
  }
  try {
    localStorage.setItem(AUTO_KEY, JSON.stringify(novo))
  } catch {
    /* modo privado */
  }
  window.dispatchEvent(new CustomEvent('relay-theme-auto-change', { detail: novo }))
  return novo
}

function _minutos(hhmm) {
  const [h, m] = String(hhmm).split(':').map(Number)
  return (h || 0) * 60 + (m || 0)
}

// "Noite" = depois do início do escuro ou antes do início do claro.
export function isNightNow(cfg = getAutoConfig(), now = new Date()) {
  const atual = now.getHours() * 60 + now.getMinutes()
  const escuro = _minutos(cfg.darkStart)
  const claro = _minutos(cfg.lightStart)
  if (escuro === claro) return false
  if (escuro > claro) return atual >= escuro || atual < claro
  return atual >= escuro && atual < claro
}

export function themeForNow(pref = getTheme(), cfg = getAutoConfig(), now = new Date()) {
  const p = normalize(pref)
  if (p === 'auto') return isNightNow(cfg, now) ? 'dark' : 'light'
  return resolveTheme(p)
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
  if (p === 'system') return getSystemTheme()
  if (p === 'auto') return isNightNow() ? 'dark' : 'light'
  return p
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
  if (pref === 'auto') syncAutoTheme({ force: true })
  try {
    window.dispatchEvent(new CustomEvent('relay-theme-change', { detail: pref }))
  } catch {
    /* sem window */
  }
  return pref
}

const ORDER = ['dark', 'light', 'system', 'auto']

export function toggleTheme() {
  const next = ORDER[(ORDER.indexOf(getTheme()) + 1) % ORDER.length]
  applyTheme(next)
  return next
}

// Liga/desliga sozinho nos horários configurados, sem trocar a preferência:
// o usuário pode alternar no botão do topo (vale até o próximo horário) e o
// automático só reaplica quando o período (dia/noite) realmente muda.
let autoTimer = null

function _periodoAtual() {
  return isNightNow() ? 'night' : 'day'
}

export function syncAutoTheme({ force = false } = {}) {
  if (getTheme() !== 'auto' || typeof document === 'undefined') return null
  const periodo = _periodoAtual()
  let anterior = null
  try {
    anterior = localStorage.getItem(PERIOD_KEY)
  } catch {
    /* modo privado */
  }
  // Já aplicado neste período: respeita uma troca manual feita no meio dele.
  if (!force && anterior === periodo) return null
  try {
    localStorage.setItem(PERIOD_KEY, periodo)
  } catch {
    /* modo privado */
  }
  const alvo = periodo === 'night' ? 'dark' : 'light'
  if (document.documentElement.getAttribute('data-theme') !== alvo) {
    document.documentElement.setAttribute('data-theme', alvo)
    try {
      window.dispatchEvent(new CustomEvent('relay-theme-change', { detail: 'auto' }))
    } catch {
      /* sem window */
    }
  }
  return alvo
}

// Troca manual dentro do modo automático: vale até o próximo horário.
export function applyTemporaryTheme(theme) {
  if (typeof document === 'undefined') return null
  const alvo = theme === 'light' ? 'light' : 'dark'
  document.documentElement.setAttribute('data-theme', alvo)
  try {
    localStorage.setItem(PERIOD_KEY, _periodoAtual())
  } catch {
    /* modo privado */
  }
  try {
    window.dispatchEvent(new CustomEvent('relay-theme-change', { detail: 'auto' }))
  } catch {
    /* sem window */
  }
  return alvo
}

export function startAutoThemeSync(intervalMs = 30000) {
  if (autoTimer || typeof window === 'undefined') return
  const tick = () => {
    try {
      syncAutoTheme()
    } catch {
      /* nunca derruba a UI por causa do tema */
    }
  }
  tick()
  autoTimer = setInterval(tick, intervalMs)
  document.addEventListener('visibilitychange', tick)
  window.addEventListener('focus', tick)
}

export const THEME_OPTIONS = ORDER
