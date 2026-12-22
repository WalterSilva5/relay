import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import Icon from '../components/Icon.jsx'
import { t, tf } from '../i18n'
import { getTheme, applyTheme, getEffectiveTheme, applyTemporaryTheme } from '../theme.js'
import { getTodosSummary, requestTodosRefresh, TODOS_CHANGED_EVENT, TODOS_REFRESH_EVENT } from '../api.js'

// Ordem do ciclo: escuro -> claro -> sistema -> automático -> escuro.
const NEXT = { dark: 'light', light: 'system', system: 'auto', auto: 'dark' }
const META = {
  dark: { icon: 'sun', title: 'Tema claro' },
  light: { icon: 'monitor', title: 'Tema do sistema' },
  system: { icon: 'clock', title: 'Tema automático (por horário)' },
  auto: { icon: 'moon', title: 'Tema escuro' },
}

// Indicador de TODOs ao lado da busca: nenhum (neutro) ou contagem com a cor
// da urgência do mais próximo de vencer (vencido/hoje/até 3 dias/no prazo).
const TONS_TODO = {
  none: 'border-border bg-surface-2 text-fg-muted',
  open: 'border-border bg-surface-2 text-fg-muted',
  ok: 'border-accent/30 bg-accent-soft text-accent',
  soon: 'border-warning/40 bg-warning-soft text-warning',
  today: 'border-danger/40 bg-danger-soft text-danger',
  overdue: 'border-danger/50 bg-danger-soft text-danger',
}

function quandoVence(iso, vencido) {
  if (!iso) return ''
  const data = new Date(iso)
  if (Number.isNaN(data.getTime())) return ''
  const hoje = new Date()
  const mesmoDia = data.toDateString() === hoje.toDateString()
  const hora = data.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })
  if (vencido) return tf('venceu {quando}', { quando: mesmoDia ? hora : data.toLocaleDateString(undefined, { day: '2-digit', month: '2-digit' }) })
  if (mesmoDia) return tf('vence hoje {hora}', { hora })
  return tf('vence {data}', { data: data.toLocaleDateString(undefined, { day: '2-digit', month: '2-digit' }) })
}

function TodoBadge() {
  const [resumo, setResumo] = useState(null)
  const nav = useNavigate()

  useEffect(() => {
    const carregar = () => getTodosSummary().then(setResumo).catch(() => {})
    carregar()
    const id = setInterval(carregar, 60000)
    window.addEventListener(TODOS_CHANGED_EVENT, carregar)
    window.addEventListener(TODOS_REFRESH_EVENT, carregar)
    window.addEventListener('focus', carregar)
    return () => {
      clearInterval(id)
      window.removeEventListener(TODOS_CHANGED_EVENT, carregar)
      window.removeEventListener(TODOS_REFRESH_EVENT, carregar)
      window.removeEventListener('focus', carregar)
    }
  }, [])

  if (!resumo) return null
  const { pending = 0, severity = 'none', nextDueAt = null, overdue = 0, nextTitle = '' } = resumo
  const vazio = pending === 0
  const quando = quandoVence(nextDueAt, overdue > 0)
  const rotulo = vazio ? t('Sem TODOs') : tf('{n} TODO(s)', { n: pending })
  const detalhe = [
    vazio ? t('Nenhum TODO pendente') : tf('{n} TODO(s) pendente(s)', { n: pending }),
    quando,
    nextTitle ? `· ${nextTitle}` : '',
  ].filter(Boolean).join(' ')

  return (
    <button
      type="button"
      onClick={() => {
        requestTodosRefresh()
        nav('/todos')
      }}
      title={detalhe}
      aria-label={detalhe}
      className={`flex h-8 items-center gap-1.5 rounded-md border px-2 text-xs font-semibold transition hover:opacity-90 ${TONS_TODO[severity] || TONS_TODO.none}`}
    >
      <Icon name={vazio ? 'check' : 'clipboard'} size={14} />
      <span className="tabular-nums">{rotulo}</span>
      {!vazio && quando && (
        <span className="hidden text-[10px] font-normal opacity-80 sm:inline">{quando}</span>
      )}
    </button>
  )
}

// Barra superior do shell: busca global, tema e (no mobile) o botão do menu.
export default function Topbar({ onOpenPalette, onOpenNav }) {
  const [theme, setTheme] = useState(() => getTheme())
  const [efetivo, setEfetivo] = useState(() => getEffectiveTheme())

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
    <header className="flex h-14 shrink-0 items-center gap-2 border-b border-border bg-surface px-3 md:px-5">
      <button
        type="button"
        onClick={onOpenNav}
        className="grid size-8 place-items-center rounded-md text-fg-muted transition hover:bg-surface-2 hover:text-fg md:hidden"
        aria-label={t('Abrir menu')}
      >
        <Icon name="menu" size={18} />
      </button>

      <button
        type="button"
        onClick={onOpenPalette}
        className="group flex h-9 w-full max-w-md items-center gap-2 rounded-md border border-border bg-bg px-2.5 text-left text-base text-fg-muted transition hover:border-border-strong hover:bg-surface"
      >
        <Icon name="search" size={15} className="text-fg-subtle" />
        <span className="flex-1 truncate">{t('Buscar ou ir para…')}</span>
        <kbd className="hidden rounded-sm border border-border bg-surface px-1.5 py-0.5 text-[10px] font-semibold text-fg-subtle sm:block">
          Ctrl K
        </kbd>
      </button>

      <div className="ml-auto flex items-center gap-1.5">
        <TodoBadge />
        <button
          type="button"
          onClick={alternarTema}
          className="grid size-8 place-items-center rounded-md text-fg-muted transition hover:bg-surface-2 hover:text-fg"
          title={t(meta.title)}
          aria-label={t(meta.title)}
        >
          <Icon name={meta.icon} size={16} />
        </button>
      </div>
    </header>
  )
}
