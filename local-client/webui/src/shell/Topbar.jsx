import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import Icon from '../components/Icon.jsx'
import WorkspaceSelector from '../components/WorkspaceSelector.jsx'
import ProjectSelector from '../components/ProjectSelector.jsx'
import NotificationCenter from './NotificationCenter.jsx'
import { t } from '../i18n'
import { getTheme, applyTheme, getEffectiveTheme, applyTemporaryTheme } from '../theme.js'
import { getLiveStatus, getSprints, getWorkspaces } from '../api.js'
import {
  getActiveProjectId,
  getActiveSprintId,
  setActiveSprintId,
  PROJECT_CHANGED_EVENT,
  SPRINT_CHANGED_EVENT,
} from './context.js'

// Ordem do ciclo: escuro -> claro -> sistema -> automático -> escuro.
const NEXT = { dark: 'light', light: 'system', system: 'auto', auto: 'dark' }
const META = {
  dark: { icon: 'sun', title: 'Tema claro' },
  light: { icon: 'monitor', title: 'Tema do sistema' },
  system: { icon: 'clock', title: 'Tema automático (por horário)' },
  auto: { icon: 'moon', title: 'Tema escuro' },
}

// Seletor de sprint do projeto ativo no contexto. Sem projeto ativo não
// renderiza; ao trocar persiste em localStorage e emite SPRINT_CHANGED_EVENT.
function SprintSelector() {
  const [projectId, setProjectId] = useState(null)
  const [sprints, setSprints] = useState([])
  const [selected, setSelected] = useState('all')
  const [open, setOpen] = useState(false)
  const rootRef = useRef(null)

  useEffect(() => {
    let mounted = true
    const sync = async () => {
      try {
        const data = await getWorkspaces()
        if (!mounted) return
        const activeWs = data?.active || (data?.workspaces || [])[0]?.id || ''
        setProjectId(activeWs ? getActiveProjectId(activeWs) : null)
      } catch {
        /* mantém o projeto atual */
      }
    }
    sync()
    const onProject = (e) => {
      const detail = e?.detail
      if (detail && detail.projectId !== undefined) {
        setProjectId(detail.projectId || null)
        return
      }
      sync()
    }
    window.addEventListener(PROJECT_CHANGED_EVENT, onProject)
    return () => {
      mounted = false
      window.removeEventListener(PROJECT_CHANGED_EVENT, onProject)
    }
  }, [])

  useEffect(() => {
    let mounted = true
    setSprints([])
    if (!projectId) {
      setSelected('all')
      setOpen(false)
      return () => { mounted = false }
    }
    setSelected(getActiveSprintId(projectId) || 'all')
    getSprints(projectId)
      .then((sp) => {
        if (mounted) setSprints(Array.isArray(sp) ? sp : [])
      })
      .catch(() => {
        if (mounted) setSprints([])
      })
    return () => { mounted = false }
  }, [projectId])

  useEffect(() => {
    if (!projectId) return undefined
    const onSprint = (e) => {
      const detail = e?.detail
      if (!detail || String(detail.projectId) !== String(projectId)) return
      setSelected(detail.sprintId == null ? 'all' : String(detail.sprintId))
    }
    window.addEventListener(SPRINT_CHANGED_EVENT, onSprint)
    return () => window.removeEventListener(SPRINT_CHANGED_EVENT, onSprint)
  }, [projectId])

  useEffect(() => {
    if (!open) return undefined
    const onDoc = (e) => {
      if (rootRef.current && !rootRef.current.contains(e.target)) setOpen(false)
    }
    const onEsc = (e) => {
      if (e.key === 'Escape') setOpen(false)
    }
    document.addEventListener('mousedown', onDoc)
    document.addEventListener('keydown', onEsc)
    return () => {
      document.removeEventListener('mousedown', onDoc)
      document.removeEventListener('keydown', onEsc)
    }
  }, [open])

  if (!projectId) return null

  const options = [
    { value: 'all', label: t('Todas as sprints') },
    { value: 'backlog', label: t('Backlog') },
    ...sprints.map((sp) => ({
      value: String(sp.id),
      label: sp.name || `Sprint ${sp.id}`,
      hint: sp.status || '',
    })),
  ]
  const current = options.find((o) => String(o.value) === String(selected)) || options[0]

  const choose = (value) => {
    setOpen(false)
    if (String(value) === String(selected)) return
    setSelected(String(value))
    setActiveSprintId(projectId, String(value))
  }

  return (
    <div className="relative min-w-0 shrink-0" ref={rootRef}>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-label={t('Sprint')}
        title={current?.label || t('Sprint')}
        className={`flex h-9 max-w-[120px] items-center gap-1.5 rounded-md border px-2 text-left text-sm shadow-xs transition md:max-w-[130px] lg:max-w-[140px]
          ${open
            ? 'border-accent bg-surface ring-2 ring-accent/20'
            : 'border-border bg-surface hover:border-border-strong hover:bg-surface-2'}`}
      >
        <Icon name="layers" size={14} className="shrink-0 text-fg-subtle" />
        <span className="min-w-0 flex-1 truncate text-sm font-medium text-fg">
          {current?.label || t('Todas as sprints')}
        </span>
        <Icon
          name="chevronLeft"
          size={12}
          className={`shrink-0 text-fg-subtle transition-transform ${open ? 'rotate-90' : '-rotate-90'}`}
        />
      </button>

      {open && (
        <div
          role="listbox"
          aria-label={t('Sprints')}
          className="absolute right-0 top-full z-[80] mt-1 w-60 max-w-[calc(100vw-1rem)] overflow-hidden rounded-lg border border-border bg-elevated p-1.5 shadow-lg"
        >
          <div className="px-1 pb-1 text-[10px] font-bold uppercase tracking-widest text-fg-subtle">
            {t('Sprint')}
          </div>
          <div className="max-h-72 overflow-y-auto">
            {options.map((o) => {
              const isSelected = String(o.value) === String(selected)
              return (
                <button
                  type="button"
                  key={o.value}
                  role="option"
                  aria-selected={isSelected}
                  onClick={() => choose(o.value)}
                  className={`flex w-full items-center gap-2 rounded-sm px-2 py-1.5 text-left text-sm transition
                    ${isSelected ? 'bg-accent-soft text-accent' : 'text-fg hover:bg-surface-2'}`}
                >
                  <span className={`min-w-0 flex-1 truncate ${isSelected ? 'font-semibold' : ''}`}>
                    {o.label}
                  </span>
                  {o.hint && (
                    <span className="shrink-0 rounded-sm bg-surface-2 px-1 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-fg-muted">
                      {o.hint}
                    </span>
                  )}
                  {isSelected && <Icon name="check" size={14} className="shrink-0" />}
                </button>
              )
            })}
          </div>
        </div>
      )}
    </div>
  )
}

// Barra superior do shell: menu mobile, contexto (workspace/projeto/sprint),
// busca/ações, gravar/reuniões, notificações e tema.
export default function Topbar({ onOpenPalette, onOpenNav }) {
  const nav = useNavigate()
  const [theme, setTheme] = useState(() => getTheme())
  const [efetivo, setEfetivo] = useState(() => getEffectiveTheme())
  const [gravando, setGravando] = useState(false)

  useEffect(() => { applyTheme(theme) }, [theme])

  // Mantém o botão sincronizado quando o tema muda em outro lugar
  // (ex.: Configurações), sem recarregar a página.
  useEffect(() => {
    const sync = () => {
      setTheme(getTheme())
      setEfetivo(getEffectiveTheme())
    }
    const onCustom = (e) => {
      if (e?.detail) {
        setTheme(e.detail)
        setEfetivo(getEffectiveTheme())
      } else sync()
    }
    window.addEventListener('storage', sync)
    window.addEventListener('relay-theme-change', onCustom)
    return () => {
      window.removeEventListener('storage', sync)
      window.removeEventListener('relay-theme-change', onCustom)
    }
  }, [])

  // Estado da gravação ao vivo (mesmo polling/evento do item Reuniões).
  useEffect(() => {
    let vivo = true
    const atualizar = () =>
      getLiveStatus()
        .then((s) => { if (vivo) setGravando(Boolean(s?.recording)) })
        .catch(() => {})
    atualizar()
    const id = setInterval(atualizar, 5000)
    window.addEventListener('relay:recording-changed', atualizar)
    return () => {
      vivo = false
      clearInterval(id)
      window.removeEventListener('relay:recording-changed', atualizar)
    }
  }, [])

  const alternarTema = () => {
    // No automático, o botão troca na hora sem desligar a agenda:
    // a próxima virada (dia/noite) reaplica o tema do horário.
    if (getTheme() === 'auto') {
      const atual = getEffectiveTheme()
      applyTemporaryTheme(atual === 'dark' ? 'light' : 'dark')
      setEfetivo(getEffectiveTheme())
      return
    }
    setTheme((atual) => NEXT[atual] || 'dark')
  }

  const meta = theme === 'auto'
    ? (efetivo === 'dark'
      ? { icon: 'sun', title: 'Tema claro' }
      : { icon: 'moon', title: 'Tema escuro' })
    : (META[theme] || META.dark)

  return (
    <header className="relative z-30 shrink-0 border-b border-border bg-surface">
      <div className="flex h-14 items-center gap-2 px-2 md:px-5">
        <button
          type="button"
          onClick={onOpenNav}
          className="grid size-9 shrink-0 place-items-center rounded-md text-fg-muted transition hover:bg-surface-2 hover:text-fg md:hidden"
          title={t('Abrir menu')}
          aria-label={t('Abrir menu')}
        >
          <Icon name="menu" size={18} />
        </button>

        <div className="hidden min-w-0 items-center gap-1.5 lg:flex">
          <WorkspaceSelector />
          <ProjectSelector />
          <SprintSelector />
        </div>

        <button
          type="button"
          onClick={onOpenPalette}
          title={t('Buscar ou executar ações (Ctrl K)')}
          aria-label={t('Buscar ou executar ações')}
          className="group flex h-9 min-w-0 flex-1 items-center gap-2 rounded-md border border-border bg-bg px-2.5 text-left text-base text-fg-muted transition hover:border-border-strong hover:bg-surface lg:max-w-md"
        >
          <Icon name="search" size={15} className="shrink-0 text-fg-subtle" />
          <span className="min-w-0 flex-1 truncate">{t('Buscar ou executar…')}</span>
          <kbd className="hidden shrink-0 rounded-sm border border-border bg-surface px-1.5 py-0.5 text-[10px] font-semibold text-fg-subtle sm:block lg:hidden xl:block">
            Ctrl K
          </kbd>
        </button>

        <div className="ml-auto flex shrink-0 items-center gap-1 sm:gap-1.5">
          <button
            type="button"
            onClick={() => nav('/reunioes')}
            title={gravando ? t('Reuniões — gravação em andamento') : t('Gravar / Reuniões')}
            aria-label={gravando ? t('Reuniões — gravação em andamento') : t('Gravar / Reuniões')}
            aria-pressed={gravando || undefined}
            className={`flex h-9 items-center gap-1.5 rounded-md border px-2 text-sm font-semibold transition
              ${gravando
                ? 'border-danger bg-danger text-danger-contrast shadow-md hover:brightness-110'
                : 'border-info bg-info-soft text-info shadow-xs hover:border-info hover:bg-info-soft/80'}`}
          >
            <span aria-hidden="true" className={gravando ? 'animate-pulse' : undefined}>
              <Icon name="mic" size={15} strokeWidth={2} />
            </span>
            <span className="hidden xl:inline">{gravando ? t('Gravando') : t('Gravar')}</span>
          </button>

          <NotificationCenter />

          <button
            type="button"
            onClick={alternarTema}
            className="grid size-9 shrink-0 place-items-center rounded-md text-fg-muted transition hover:bg-surface-2 hover:text-fg"
            title={t(meta.title)}
            aria-label={t(meta.title)}
          >
            <Icon name={meta.icon} size={16} />
          </button>
        </div>
      </div>

      {/* Mobile/tablet: contexto em linha compacta própria (cabe em 390px). */}
      <div className="flex items-center gap-1.5 border-t border-border/60 px-2 py-1.5 lg:hidden">
        <WorkspaceSelector />
        <ProjectSelector />
        <SprintSelector />
      </div>
    </header>
  )
}
