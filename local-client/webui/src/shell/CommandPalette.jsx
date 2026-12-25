import { Fragment, useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import Icon from '../components/Icon.jsx'
import { api, addTodo } from '../api'
import { t } from '../i18n'
import { useToast } from '../ui'

const PAGES = [
  ['/hoje', 'Hoje', 'sun', 'inicio cockpit'],
  ['/board', 'Trabalho', 'board', 'board kanban'],
  ['/reviews', 'Código', 'clipboard', 'reviews code review'],
  ['/gestao', 'Gestão', 'users', 'pessoas 1:1 time'],
  ['/conhecimento', 'Conhecimento', 'brain', 'base memoria biblioteca estudos skills guia'],
  ['/reunioes', 'Reuniões', 'mic', 'gravar transcricoes'],
  ['/todos', 'TODOs', 'check', 'tarefas pendencias para hoje'],
  ['/calendario', 'Calendário', 'calendar', 'agenda metas'],
  ['/dashboard', 'Dashboard', 'dashboard', 'visao geral metricas'],
  ['/assistente', 'Assistente', 'sparkles', 'agente ia chat'],
  ['/projetos', 'Projetos', 'folder', 'projects'],
  ['/ferramentas', 'Ferramentas', 'briefcase', 'tools'],
  ['/configuracoes', 'Configurações', 'settings', 'ajustes'],
]

const ACTIONS = [
  { id: 'new-todo', label: 'Novo TODO', icon: 'plus', hint: 'N', keywords: 'criar adicionar capturar' },
  { id: 'open-reunioes', label: 'Abrir Reuniões / Gravar', icon: 'mic', hint: 'R', keywords: 'reuniao gravar' },
  { id: 'close-day', label: 'Encerrar o dia', icon: 'clock', keywords: 'fechamento fechar dia' },
]

// Paleta (⌘K / Ctrl K / /): navegação pelas áreas + busca global + ações
// rápidas. O modo "todo" abre um campo de captura inline (N / Novo TODO).
export default function CommandPalette({ open, onOpenChange, initialMode = 'search' }) {
  const nav = useNavigate()
  const toast = useToast()
  const [q, setQ] = useState('')
  const [dados, setDados] = useState(null)
  const [idx, setIdx] = useState(0)
  const [mode, setMode] = useState('search')
  const [todoText, setTodoText] = useState('')
  const [saving, setSaving] = useState(false)
  const quickRef = useRef(false)

  // Ctrl/⌘ N na página ou qualquer componente pode abrir a captura de TODO.
  useEffect(() => {
    const onQuick = () => {
      quickRef.current = true
      setMode('todo')
      onOpenChange?.(true)
    }
    window.addEventListener('relay:quick-todo', onQuick)
    return () => window.removeEventListener('relay:quick-todo', onQuick)
  }, [onOpenChange])

  useEffect(() => {
    if (!open) return
    setQ('')
    setDados(null)
    setIdx(0)
    setTodoText('')
    setSaving(false)
    if (quickRef.current) {
      quickRef.current = false
      setMode('todo')
    } else {
      setMode(initialMode === 'todo' ? 'todo' : 'search')
    }
  }, [open, initialMode])

  useEffect(() => {
    if (!open || mode !== 'search') return undefined
    const term = q.trim()
    if (!term) {
      setDados(null)
      return undefined
    }
    const id = setTimeout(() => {
      api.get('/search', { params: { q: term, limit: 6 } })
        .then((r) => setDados(r.data))
        .catch(() => setDados(null))
    }, 180)
    return () => clearTimeout(id)
  }, [q, open, mode])

  const itens = useMemo(() => {
    if (mode === 'todo') return []
    const term = q.trim().toLowerCase()
    const match = (label, extra = '') =>
      !term || `${label} ${t(label)} ${extra}`.toLowerCase().includes(term)

    const acoes = ACTIONS
      .filter((a) => match(a.label, a.keywords))
      .map((a) => ({ ...a, kind: 'action', group: 'Ações' }))

    const paginas = PAGES
      .filter(([, label, , keywords]) => match(label, keywords))
      .map(([to, label, icon]) => ({ kind: 'page', group: 'Ir para', to, label, icon }))

    if (!dados) return [...acoes, ...paginas]

    const projetos = (dados.projects || []).map((p) => ({
      kind: 'project', group: 'Resultados', to: `/board/${p.id}`, label: p.name, hint: p.key, icon: 'folder',
    }))
    const cards = (dados.tasks || []).map((x) => ({
      kind: 'task', group: 'Resultados', to: '/board', label: `${x.code} · ${x.title}`, icon: 'board',
    }))
    const reunioes = (dados.recordings || []).map((r) => ({
      kind: 'recording', group: 'Resultados', to: '/reunioes', label: r.title || t('(sem título)'), hint: r.topic, icon: 'mic',
    }))
    return [...acoes, ...paginas, ...projetos, ...cards, ...reunioes].slice(0, 22)
  }, [q, dados, mode])

  useEffect(() => {
    setIdx(0)
  }, [q, mode, itens.length])

  const atual = itens[idx] || itens[0] || null

  const abrirItem = (item) => {
    if (!item) return
    if (item.kind === 'action') {
      if (item.id === 'new-todo') {
        setQ('')
        setTodoText('')
        setMode('todo')
        return
      }
      if (item.id === 'open-reunioes') {
        onOpenChange(false)
        nav('/reunioes')
        return
      }
      if (item.id === 'close-day') {
        onOpenChange(false)
        window.dispatchEvent(new CustomEvent('relay:open-day-closing'))
        return
      }
      return
    }
    onOpenChange(false)
    nav(item.to)
  }

  const criarTodo = async () => {
    const texto = todoText.trim()
    if (!texto || saving) return
    setSaving(true)
    try {
      await addTodo({ text: texto })
      toast?.({ title: t('TODO criado.'), tone: 'success' })
      setTodoText('')
      onOpenChange(false)
    } catch (e) {
      toast?.({
        title: t('Não foi possível criar o TODO.'),
        description: e?.response?.data?.detail || String(e?.message || e),
        tone: 'danger',
      })
    } finally {
      setSaving(false)
    }
  }

  const onKey = (e) => {
    if (mode === 'todo') {
      if (e.key === 'Escape') {
        e.preventDefault()
        onOpenChange(false)
      } else if (e.key === 'Enter') {
        e.preventDefault()
        criarTodo()
      }
      return
    }
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setIdx((i) => Math.min(i + 1, Math.max(0, itens.length - 1)))
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setIdx((i) => Math.max(i - 1, 0))
    } else if (e.key === 'Enter') {
      e.preventDefault()
      abrirItem(atual)
    } else if (e.key === 'Escape') {
      e.preventDefault()
      onOpenChange(false)
    }
  }

  if (!open) return null

  return (
    <div
      className="fixed inset-0 z-[100] flex items-start justify-center bg-fg/40 px-4 pt-[12vh] backdrop-blur-sm"
      onClick={() => onOpenChange(false)}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label={mode === 'todo' ? t('Novo TODO') : t('Busca e ações')}
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-xl overflow-hidden rounded-xl border border-border bg-elevated shadow-lg"
      >
        <div className="flex items-center gap-2 border-b border-border px-3">
          <Icon name={mode === 'todo' ? 'plus' : 'search'} size={16} className="text-fg-subtle" />
          {mode === 'todo' ? (
            <input
              key="todo-input"
              autoFocus
              value={todoText}
              onChange={(e) => setTodoText(e.target.value)}
              onKeyDown={onKey}
              placeholder={t('Descreva o TODO e pressione Enter…')}
              disabled={saving}
              className="h-12 w-full bg-transparent text-md text-fg placeholder:text-fg-subtle focus:outline-none disabled:opacity-60"
            />
          ) : (
            <input
              key="search-input"
              autoFocus
              value={q}
              onChange={(e) => setQ(e.target.value)}
              onKeyDown={onKey}
              placeholder={t('Buscar páginas, projetos, cards e reuniões…')}
              className="h-12 w-full bg-transparent text-md text-fg placeholder:text-fg-subtle focus:outline-none"
            />
          )}
          <kbd className="shrink-0 rounded-sm border border-border px-1.5 py-0.5 text-[10px] font-semibold text-fg-subtle">Esc</kbd>
        </div>

        {mode === 'todo' ? (
          <div className="p-3">
            <div className="flex items-center justify-between gap-2">
              <p className="text-xs text-fg-muted">
                {saving ? t('Salvando…') : t('O TODO entra na lista de pendências do Hoje.')}
              </p>
              <button
                type="button"
                onClick={criarTodo}
                disabled={saving || !todoText.trim()}
                className="inline-flex h-8 shrink-0 items-center rounded-md border border-transparent bg-accent px-3 text-sm font-medium text-accent-contrast shadow-xs transition hover:bg-accent-hover disabled:pointer-events-none disabled:opacity-50"
              >
                {t('Criar TODO')}
              </button>
            </div>
          </div>
        ) : (
          <>
            <div className="max-h-80 overflow-y-auto p-1.5">
              {itens.length === 0 && (
                <div className="px-3 py-6 text-center text-sm text-fg-muted">{t('Nada encontrado.')}</div>
              )}
              {itens.map((it, i) => {
                const mostrarGrupo = i === 0 || itens[i - 1].group !== it.group
                return (
                  <Fragment key={`${it.kind}-${it.id || it.to || it.label}-${i}`}>
                    {mostrarGrupo && (
                      <div className="px-2.5 pb-1 pt-2 text-[10px] font-bold uppercase tracking-widest text-fg-subtle">
                        {it.group}
                      </div>
                    )}
                    <button
                      type="button"
                      onMouseEnter={() => setIdx(i)}
                      onClick={() => abrirItem(it)}
                      className={`flex w-full items-center gap-2.5 rounded-md px-2.5 py-2 text-left text-base transition
                        ${i === idx ? 'bg-accent-soft text-accent' : 'text-fg hover:bg-surface-2'}`}
                    >
                      <Icon name={it.icon || 'search'} size={15} className="shrink-0" />
                      <span className="min-w-0 flex-1 truncate">{t(it.label)}</span>
                      {it.hint && <span className="shrink-0 text-xs text-fg-muted">{it.hint}</span>}
                    </button>
                  </Fragment>
                )
              })}
            </div>

            <div className="flex items-center gap-3 border-t border-border px-3 py-2 text-[11px] text-fg-subtle">
              <span>↑↓ {t('navegar')}</span>
              <span>↵ {t('abrir')}</span>
              <span className="ml-auto hidden sm:inline">{t('Busca em todo o workspace')}</span>
            </div>
          </>
        )}
      </div>
    </div>
  )
}
