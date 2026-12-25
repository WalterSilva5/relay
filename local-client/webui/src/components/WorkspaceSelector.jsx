import { useEffect, useRef, useState } from 'react'
import Swal from 'sweetalert2'
import { getWorkspaces, setActiveWorkspace, createWorkspace } from '../api'
import Icon from './Icon.jsx'
import { t } from '../i18n'

// Seletor de workspace compacto para a topbar: botão h-9 com emoji + nome
// truncado + chevron; o dropdown traz busca (quando há muitos), opção de criar
// e abre no mesmo padrão de lista do MenuSelect.
export default function WorkspaceSelector() {
  const [workspaces, setWorkspaces] = useState([])
  const [active, setActive] = useState('')
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const rootRef = useRef(null)

  useEffect(() => {
    let mounted = true
    ;(async () => {
      try {
        const data = await getWorkspaces()
        if (!mounted) return
        setWorkspaces(data.workspaces || [])
        setActive(data.active || '')
      } catch (err) {
        console.error('Failed to load workspaces', err)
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

  const current = workspaces.find((ws) => String(ws.id) === String(active))
  const term = query.trim().toLowerCase()
  const list = term
    ? workspaces.filter((ws) => `${ws.name || ''} ${ws.icon || ''} ${ws.description || ''}`.toLowerCase().includes(term))
    : workspaces

  const choose = (id) => {
    setOpen(false)
    if (String(id) !== String(active)) handleChange(id)
  }

  const handleChange = async (id) => {
    const anterior = active
    setActive(id)
    try {
      await setActiveWorkspace(id)
      // Recarrega a aplicação inteira para descartar todo estado em memória e
      // os caches do dia (TODOs/meta) do workspace anterior.
      try {
        localStorage.removeItem('relay.todaySnapshot')
        localStorage.removeItem('relay.dayGoal')
      } catch {
        /* sem storage */
      }
      window.location.reload()
    } catch (err) {
      console.error('Failed to set active workspace', err)
      setActive(anterior)
    }
  }

  const handleCreate = async () => {
    const { value: name } = await Swal.fire({
      title: t('Novo workspace'),
      input: 'text',
      inputLabel: t('Nome do novo workspace:'),
      inputPlaceholder: 'Ex: Migração GX',
      showCancelButton: true,
      confirmButtonText: t('Criar'),
      cancelButtonText: t('Cancelar'),
      inputValidator: (v) => (!v || !v.trim() ? t('Informe um nome') : null),
    })
    if (!name) return
    const { value: icon } = await Swal.fire({
      title: t('Ícone (emoji, opcional):'),
      input: 'text',
      inputPlaceholder: '📁',
      inputValue: '📁',
      showCancelButton: true,
      confirmButtonText: t('Criar'),
      cancelButtonText: t('Cancelar'),
    })
    try {
      const ws = await createWorkspace({ name: name.trim(), icon: (icon || '📁').trim() || '📁' })
      await setActiveWorkspace(ws.id)
      try {
        localStorage.removeItem('relay.todaySnapshot')
        localStorage.removeItem('relay.dayGoal')
      } catch {
        /* sem storage */
      }
      window.location.reload()
    } catch (e) {
      Swal.fire({ icon: 'error', title: t('Erro'), text: e.response?.data?.detail || String(e.message || e) })
    }
  }

  return (
    <div className="relative min-w-0 shrink-0" ref={rootRef}>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-label={t('Workspace')}
        title={current?.name || t('Selecione um workspace')}
        className={`flex h-9 max-w-[112px] items-center gap-1.5 rounded-md border px-2 text-left text-sm shadow-xs transition md:max-w-[130px] lg:max-w-[150px]
          ${open
            ? 'border-accent bg-surface ring-2 ring-accent/20'
            : 'border-border bg-surface hover:border-border-strong hover:bg-surface-2'}`}
      >
        <span aria-hidden="true" className="shrink-0 text-base leading-none">{current?.icon || '📁'}</span>
        <span className={`min-w-0 flex-1 truncate text-sm ${current ? 'font-semibold text-fg' : 'text-fg-muted'}`}>
          {current?.name || t('Workspace')}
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
          aria-label={t('Workspaces')}
          className="absolute left-0 top-full z-[80] mt-1 w-64 max-w-[calc(100vw-1rem)] overflow-hidden rounded-lg border border-border bg-elevated p-1.5 shadow-lg"
        >
          <div className="mb-1 flex items-center justify-between gap-2 px-1">
            <span className="text-[10px] font-bold uppercase tracking-widest text-fg-subtle">{t('Workspace')}</span>
            <button
              type="button"
              onClick={() => { setOpen(false); handleCreate() }}
              title={t('Novo workspace')}
              aria-label={t('Novo workspace')}
              className="grid size-6 place-items-center rounded-sm border border-border-strong bg-surface text-fg-muted shadow-xs transition hover:border-accent hover:bg-accent-soft hover:text-accent"
            >
              <Icon name="plus" size={13} strokeWidth={2} />
            </button>
          </div>

          {workspaces.length > 5 && (
            <input
              autoFocus
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={t('Buscar...')}
              className="mb-1 h-8 w-full rounded-sm border border-border bg-bg px-2 text-xs text-fg placeholder:text-fg-subtle focus-visible:border-accent focus-visible:outline-none"
            />
          )}

          <div className="max-h-72 overflow-y-auto">
            {list.map((ws) => {
              const selected = String(ws.id) === String(active)
              return (
                <button
                  type="button"
                  key={ws.id}
                  role="option"
                  aria-selected={selected}
                  onClick={() => choose(ws.id)}
                  className={`flex w-full items-center gap-2 rounded-sm px-2 py-1.5 text-left text-sm transition
                    ${selected ? 'bg-accent-soft text-accent' : 'text-fg hover:bg-surface-2'}`}
                >
                  <span aria-hidden="true" className="shrink-0 text-base leading-none">{ws.icon || '📁'}</span>
                  <span className="min-w-0 flex-1">
                    <span className={`block truncate ${selected ? 'font-semibold' : ''}`}>{ws.name}</span>
                    {ws.description && <span className="block truncate text-xs text-fg-muted">{ws.description}</span>}
                  </span>
                  {selected && <Icon name="check" size={14} className="shrink-0" />}
                </button>
              )
            })}
            {list.length === 0 && (
              <div className="px-2 py-3 text-center text-xs text-fg-muted">
                {workspaces.length === 0 ? t('Nenhum workspace') : t('Nada encontrado')}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
