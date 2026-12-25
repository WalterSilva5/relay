import { useEffect, useRef, useState } from 'react'
import { useNavigate, useLocation } from 'react-router-dom'
import Swal from 'sweetalert2'
import { getProjects, createProject, getWorkspaces } from '../api'
import Icon from './Icon.jsx'
import { t } from '../i18n'
import {
  getActiveProjectId,
  setActiveProjectId,
  PROJECT_CHANGED_EVENT,
} from '../shell/context.js'

// Seletor de projeto compacto para a topbar. O valor ativo vem do contexto
// persistido (workspace -> projeto) e a troca NÃO força ida ao board: só
// navega se a rota atual já for do board; nas demais telas o evento
// PROJECT_CHANGED_EVENT avisa quem precisa recarregar.
export default function ProjectSelector() {
  const [projects, setProjects] = useState([])
  const [activeWs, setActiveWs] = useState('')
  const [activeProject, setActiveProject] = useState('')
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const rootRef = useRef(null)
  const nav = useNavigate()
  const location = useLocation()

  useEffect(() => {
    let mounted = true
    ;(async () => {
      const [wsRes, pRes] = await Promise.allSettled([getWorkspaces(), getProjects()])
      if (!mounted) return
      if (wsRes.status === 'fulfilled') {
        const data = wsRes.value || {}
        const wsList = data.workspaces || []
        const active = data.active || wsList[0]?.id || ''
        setActiveWs(active)
        setActiveProject(active ? (getActiveProjectId(active) || '') : '')
      }
      if (pRes.status === 'fulfilled') {
        const data = pRes.value
        setProjects(Array.isArray(data) ? data : (data?.projects || []))
      }
    })()
    return () => {
      mounted = false
    }
  }, [])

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

  useEffect(() => {
    if (!open) setQuery('')
  }, [open])

  // Quando a rota é /board/:projectId, mantém o contexto alinhado ao board aberto.
  useEffect(() => {
    const m = location.pathname.match(/^\/board\/([^/]+)/)
    if (!m) return
    const pid = m[1]
    if (activeWs && getActiveProjectId(activeWs) !== String(pid)) {
      setActiveProjectId(activeWs, pid)
    }
    setActiveProject(String(pid))
  }, [location.pathname, activeWs])

  // Outros pontos (paleta, páginas, criação) podem mudar o projeto ativo.
  useEffect(() => {
    const onChanged = (e) => {
      const detail = e?.detail
      if (detail && activeWs && String(detail.workspaceId || '') !== String(activeWs)) return
      if (detail && detail.projectId !== undefined) {
        setActiveProject(detail.projectId ? String(detail.projectId) : '')
        return
      }
      setActiveProject(activeWs ? (getActiveProjectId(activeWs) || '') : '')
    }
    window.addEventListener(PROJECT_CHANGED_EVENT, onChanged)
    return () => window.removeEventListener(PROJECT_CHANGED_EVENT, onChanged)
  }, [activeWs])

  const current = projects.find((p) => String(p.id) === String(activeProject))
  const term = query.trim().toLowerCase()
  const list = term
    ? projects.filter((p) => `${p.name || ''} ${p.key || ''} ${p.description || ''}`.toLowerCase().includes(term))
    : projects

  const choose = (pid) => {
    setOpen(false)
    if (String(pid) !== String(activeProject)) handleChange(pid)
  }

  const handleChange = (pid) => {
    const id = String(pid)
    setActiveProject(id)
    if (activeWs) setActiveProjectId(activeWs, id)
    // Se já estamos no board (índice ou projeto), abre o board escolhido.
    // Nas outras telas permanece na tela atual; o evento avisa os interessados.
    if (location.pathname === '/board' || location.pathname.startsWith('/board/')) {
      if (location.pathname !== `/board/${id}`) nav(`/board/${id}`)
    }
  }

  const handleCreate = async () => {
    const { value: name } = await Swal.fire({
      title: t('Novo projeto'),
      input: 'text',
      inputLabel: t('Nome do novo projeto:'),
      inputPlaceholder: 'Ex: Migração GX',
      showCancelButton: true,
      confirmButtonText: t('Criar'),
      cancelButtonText: t('Cancelar'),
      inputValidator: (v) => (!v || !v.trim() ? t('Informe um nome') : null),
    })
    if (!name) return
    const suggested = name.trim().slice(0, 4).toUpperCase().replace(/[^A-Z0-9]/g, '')
    const { value: key } = await Swal.fire({
      title: t('Chave (ex: DEMO):'),
      input: 'text',
      inputValue: suggested,
      inputPlaceholder: 'DEMO',
      showCancelButton: true,
      confirmButtonText: t('Criar'),
      cancelButtonText: t('Cancelar'),
      inputValidator: (v) => (!v || !v.trim() ? t('Informe uma chave') : null),
    })
    if (!key) return
    try {
      const p = await createProject({ name: name.trim(), key: key.trim().toUpperCase() })
      setProjects((prev) => [...prev, p])
      if (activeWs) setActiveProjectId(activeWs, String(p.id))
      setActiveProject(String(p.id))
      nav(`/board/${p.id}`)
    } catch (e) {
      Swal.fire({ icon: 'error', title: t('Erro'), text: e.response?.data?.detail || String(e.message || e) })
    }
  }

  return (
    <div className="relative min-w-0 flex-1 lg:flex-none" ref={rootRef}>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-label={t('Projeto')}
        title={current?.name || t('Selecione um projeto')}
        className={`flex h-9 w-full items-center gap-1.5 rounded-md border px-2 text-left text-sm shadow-xs transition lg:w-auto lg:max-w-[160px]
          ${open
            ? 'border-accent bg-surface ring-2 ring-accent/20'
            : 'border-border bg-surface hover:border-border-strong hover:bg-surface-2'}`}
      >
        <Icon name="folder" size={15} className="shrink-0 text-accent" />
        <span className={`min-w-0 flex-1 truncate text-sm ${current ? 'font-semibold text-fg' : 'text-fg-muted'}`}>
          {current?.name || t('Selecione um projeto')}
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
          aria-label={t('Projetos')}
          className="absolute left-0 top-full z-[80] mt-1 w-60 max-w-[calc(100vw-1rem)] overflow-hidden rounded-lg border border-border bg-elevated p-1.5 shadow-lg md:w-72"
        >
          <div className="mb-1 flex items-center justify-between gap-2 px-1">
            <span className="text-[10px] font-bold uppercase tracking-widest text-fg-subtle">{t('Projeto')}</span>
            <button
              type="button"
              onClick={() => { setOpen(false); handleCreate() }}
              title={t('Novo projeto')}
              aria-label={t('Novo projeto')}
              className="grid size-6 place-items-center rounded-sm border border-border-strong bg-surface text-fg-muted shadow-xs transition hover:border-accent hover:bg-accent-soft hover:text-accent"
            >
              <Icon name="plus" size={13} strokeWidth={2} />
            </button>
          </div>

          {projects.length > 5 && (
            <input
              autoFocus
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={t('Buscar...')}
              className="mb-1 h-8 w-full rounded-sm border border-border bg-bg px-2 text-xs text-fg placeholder:text-fg-subtle focus-visible:border-accent focus-visible:outline-none"
            />
          )}

          <div className="max-h-72 overflow-y-auto">
            {list.map((p) => {
              const selected = String(p.id) === String(activeProject)
              return (
                <button
                  type="button"
                  key={p.id}
                  role="option"
                  aria-selected={selected}
                  onClick={() => choose(p.id)}
                  className={`flex w-full items-center gap-2 rounded-sm px-2 py-1.5 text-left text-sm transition
                    ${selected ? 'bg-accent-soft text-accent' : 'text-fg hover:bg-surface-2'}`}
                >
                  {p.key && (
                    <span className="shrink-0 rounded-sm bg-accent-soft px-1.5 py-0.5 text-[10px] font-bold tracking-wide text-accent">
                      {p.key}
                    </span>
                  )}
                  <span className="min-w-0 flex-1">
                    <span className={`block truncate ${selected ? 'font-semibold' : ''}`}>{p.name}</span>
                    {(p.description || '').trim() && (
                      <span className="block truncate text-xs text-fg-muted">{p.description.trim()}</span>
                    )}
                  </span>
                  {selected && <Icon name="check" size={14} className="shrink-0" />}
                </button>
              )
            })}
            {list.length === 0 && (
              <div className="px-2 py-3 text-center text-xs text-fg-muted">
                {projects.length === 0 ? t('Nenhum projeto neste workspace') : t('Nada encontrado')}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}

export { getActiveProjectId, setActiveProjectId }
