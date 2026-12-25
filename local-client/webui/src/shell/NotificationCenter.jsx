import { useCallback, useEffect, useRef, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import Icon from '../components/Icon.jsx'
import { t, tf } from '../i18n'
import {
  dismissReminder,
  getCoachConfig,
  getCoachTip,
  getDayClosing,
  getDueReminders,
  getPendingTodos,
  snoozeTodo,
  updateTodo,
  TODOS_CHANGED_EVENT,
  TODOS_REFRESH_EVENT,
} from '../api'

// Sino de notificações do shell: agrega TODOs para agora, lembretes por
// horário, fechamento do dia e (ao abrir) a dica do coach num painel
// não bloqueante que fecha com Esc/click fora.

function BellIcon({ size = 18 }) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M18 8.5a6 6 0 1 0-12 0c0 6-2.5 7.5-2.5 7.5h17S18 14.5 18 8.5ZM13.7 20a2 2 0 0 1-3.4 0" />
    </svg>
  )
}

export default function NotificationCenter() {
  const nav = useNavigate()
  const location = useLocation()
  const [open, setOpen] = useState(false)
  const [pending, setPending] = useState({ count: 0, items: [] })
  const [reminders, setReminders] = useState({ items: [], todos: null })
  const [closing, setClosing] = useState(null)
  const [tip, setTip] = useState(null)
  const [now, setNow] = useState(() => new Date())
  const rootRef = useRef(null)
  const vivoRef = useRef(true)
  const lastTipAtRef = useRef(0)

  const refresh = useCallback(async () => {
    const [p, r, c] = await Promise.allSettled([
      getPendingTodos(),
      getDueReminders(),
      getDayClosing(),
    ])
    if (!vivoRef.current) return
    if (p.status === 'fulfilled') setPending(p.value || { count: 0, items: [] })
    if (r.status === 'fulfilled') setReminders(r.value || { items: [], todos: null })
    if (c.status === 'fulfilled') setClosing(c.value || null)
    setNow(new Date())
  }, [])

  const loadCoachTip = useCallback(async () => {
    // Evita chamadas de IA em excesso: no máximo uma tentativa a cada 5 min.
    if (Date.now() - lastTipAtRef.current < 5 * 60 * 1000) return
    lastTipAtRef.current = Date.now()
    try {
      const cfg = await getCoachConfig()
      if (!vivoRef.current || cfg?.enabled === false) return
      const data = await getCoachTip()
      const text = String(data?.tip || '').trim()
      if (!vivoRef.current || !text) return
      setTip({ tip: text, category: String(data?.category || '').trim() })
    } catch {
      /* sem provedor/erro: silencioso */
    }
  }, [])

  useEffect(() => {
    vivoRef.current = true
    refresh()
    const id = setInterval(refresh, 30000)
    const onFocus = () => refresh()
    window.addEventListener(TODOS_CHANGED_EVENT, refresh)
    window.addEventListener(TODOS_REFRESH_EVENT, refresh)
    window.addEventListener('focus', onFocus)
    return () => {
      vivoRef.current = false
      clearInterval(id)
      window.removeEventListener(TODOS_CHANGED_EVENT, refresh)
      window.removeEventListener(TODOS_REFRESH_EVENT, refresh)
      window.removeEventListener('focus', onFocus)
    }
  }, [refresh])

  useEffect(() => {
    if (!open) return
    refresh()
    loadCoachTip()
  }, [open, refresh, loadCoachTip])

  useEffect(() => {
    setOpen(false)
  }, [location.pathname])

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

  const pendingCount = Number(pending?.count ?? (pending?.items || []).length) || 0
  const pendingItems = pending?.items || []
  const reminderItems = reminders?.items || []
  const startHour = closing?.startHour
  const closingDue = Boolean(
    closing
    && startHour != null
    && !closing.closed
    && now.getHours() >= Number(startHour),
  )
  const badgeCount = pendingCount + reminderItems.length + (closingDue ? 1 : 0)

  const go = (to) => {
    setOpen(false)
    nav(to)
  }

  const concluir = async (item) => {
    setPending((atual) => ({
      ...atual,
      count: Math.max(0, (atual.count ?? (atual.items || []).length) - 1),
      items: (atual.items || []).filter((x) => x.id !== item.id),
    }))
    try {
      await updateTodo(item.id, { done: true })
      refresh()
    } catch {
      refresh()
    }
  }

  const adiar = async (item) => {
    setPending((atual) => ({
      ...atual,
      count: Math.max(0, (atual.count ?? (atual.items || []).length) - 1),
      items: (atual.items || []).filter((x) => x.id !== item.id),
    }))
    try {
      await snoozeTodo(item.id, 10)
      refresh()
    } catch {
      refresh()
    }
  }

  const dispensarLembrete = async (id) => {
    setReminders((atual) => ({
      ...atual,
      items: (atual.items || []).filter((i) => i.id !== id),
    }))
    try {
      await dismissReminder(id)
      refresh()
    } catch {
      refresh()
    }
  }

  const abrirFechamento = () => {
    setOpen(false)
    window.dispatchEvent(new CustomEvent('relay:open-day-closing'))
  }

  const hasContent = badgeCount > 0 || Boolean(tip)

  return (
    <div className="relative" ref={rootRef}>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-label={badgeCount > 0 ? tf('Central de notificações ({n})', { n: badgeCount }) : t('Central de notificações')}
        title={t('Central de notificações')}
        aria-haspopup="dialog"
        aria-expanded={open}
        className={`relative grid size-9 shrink-0 place-items-center rounded-md transition
          ${open
            ? 'bg-surface-2 text-fg'
            : 'text-fg-muted hover:bg-surface-2 hover:text-fg'}`}
      >
        <BellIcon size={18} />
        {badgeCount > 0 && (
          <span
            aria-hidden="true"
            className="absolute -right-0.5 -top-0.5 grid h-4 min-w-4 place-items-center rounded-full bg-danger px-1 text-[10px] font-bold leading-none text-danger-contrast"
          >
            {badgeCount > 9 ? '9+' : badgeCount}
          </span>
        )}
      </button>

      {open && (
        <div
          role="dialog"
          aria-label={t('Central de notificações')}
          className="absolute right-0 top-full z-[90] mt-2 w-[min(22rem,calc(100vw-1rem))] max-h-[calc(100vh-5rem)] overflow-y-auto rounded-xl border border-border bg-elevated shadow-lg"
        >
          <div className="sticky top-0 z-10 flex items-center justify-between gap-2 border-b border-border bg-elevated px-3 py-2.5">
            <h2 className="text-sm font-semibold text-fg">{t('Notificações')}</h2>
            <button
              type="button"
              onClick={() => setOpen(false)}
              title={t('Fechar')}
              aria-label={t('Fechar notificações')}
              className="grid size-7 place-items-center rounded-md text-fg-muted transition hover:bg-surface-2 hover:text-fg"
            >
              <Icon name="close" size={14} />
            </button>
          </div>

          {!hasContent && (
            <div className="px-4 py-8 text-center">
              <p className="text-sm font-medium text-fg">{t('Tudo em dia.')}</p>
              <p className="mt-1 text-xs text-fg-muted">{t('Sem pendências, lembretes ou avisos agora.')}</p>
            </div>
          )}

          {pendingCount > 0 && (
            <section className="border-b border-border px-3 py-3">
              <div className="flex items-center justify-between gap-2">
                <h3 className="text-[10px] font-bold uppercase tracking-widest text-fg-subtle">
                  {t('Para agora')}
                </h3>
                <span className="rounded-full bg-warning-soft px-1.5 text-[10px] font-bold text-warning">
                  {pendingCount}
                </span>
              </div>
              <ul className="mt-2 space-y-1.5">
                {pendingItems.slice(0, 5).map((item) => (
                  <li key={item.id} className="rounded-md border border-border bg-surface-2 p-2">
                    <div className="flex min-w-0 items-start gap-1.5">
                      {item.code && (
                        <span className="shrink-0 font-mono text-[11px] text-fg-muted">{item.code}</span>
                      )}
                      <p className="min-w-0 flex-1 text-sm leading-snug text-fg">
                        {item.priorityNum ? `#${item.priorityNum} ` : ''}{item.text}
                      </p>
                    </div>
                    <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => concluir(item)}
                        className="inline-flex h-6 items-center gap-1 rounded-md border border-border bg-surface px-2 text-[11px] font-medium text-fg transition hover:border-accent hover:text-accent"
                      >
                        <Icon name="check" size={11} />
                        {t('Concluir')}
                      </button>
                      <button
                        type="button"
                        onClick={() => adiar(item)}
                        className="inline-flex h-6 items-center gap-1 rounded-md border border-border bg-surface px-2 text-[11px] font-medium text-fg-muted transition hover:border-accent hover:text-accent"
                      >
                        <Icon name="clock" size={11} />
                        {t('Adiar 10min')}
                      </button>
                    </div>
                  </li>
                ))}
              </ul>
              {pendingCount > pendingItems.length && pendingItems.length > 0 && (
                <p className="mt-1.5 text-[11px] text-fg-muted">
                  {tf('+{n} outro(s) pendente(s)', { n: pendingCount - pendingItems.length })}
                </p>
              )}
              <button
                type="button"
                onClick={() => go('/todos')}
                className="mt-2 inline-flex text-xs font-semibold text-accent hover:underline"
              >
                {t('Abrir TODOs')}
              </button>
            </section>
          )}

          {reminderItems.length > 0 && (
            <section className="border-b border-border px-3 py-3">
              <h3 className="text-[10px] font-bold uppercase tracking-widest text-fg-subtle">
                {t('Lembretes')}
              </h3>
              <ul className="mt-2 space-y-1.5">
                {reminderItems.map((item) => (
                  <li key={item.id} className="rounded-md border border-info/30 bg-info-soft/60 p-2">
                    <div className="flex items-start gap-2">
                      <div className="min-w-0 flex-1">
                        <p className="text-sm font-semibold leading-snug text-fg">{item.title}</p>
                        <p className="text-[11px] text-fg-muted">{item.time}</p>
                        {item.message && (
                          <p className="mt-1 text-xs leading-relaxed text-fg-muted">{item.message}</p>
                        )}
                      </div>
                      <button
                        type="button"
                        onClick={() => dispensarLembrete(item.id)}
                        title={t('Dispensar')}
                        aria-label={t('Dispensar lembrete')}
                        className="grid size-6 shrink-0 place-items-center rounded-md text-fg-muted transition hover:bg-surface hover:text-fg"
                      >
                        <Icon name="close" size={12} />
                      </button>
                    </div>
                  </li>
                ))}
              </ul>
              <button
                type="button"
                onClick={() => go('/todos?tab=hoje')}
                className="mt-2 inline-flex text-xs font-semibold text-accent hover:underline"
              >
                {t('Abrir TODOs')}
              </button>
            </section>
          )}

          {closingDue && (
            <section className="border-b border-border px-3 py-3 last:border-b-0">
              <h3 className="text-[10px] font-bold uppercase tracking-widest text-fg-subtle">
                {t('Fechamento do dia')}
              </h3>
              <div className="mt-2 rounded-md border border-warning/40 bg-warning-soft/60 p-2">
                <p className="text-sm font-semibold text-fg">{t('Encerrar o dia')}</p>
                <p className="mt-0.5 text-xs leading-relaxed text-fg-muted">
                  {tf('Já passou das {hora}h. Feche o dia para concluir a rotina de hoje.', { hora: startHour })}
                </p>
                <button
                  type="button"
                  onClick={abrirFechamento}
                  className="mt-2 inline-flex h-7 items-center rounded-md border border-transparent bg-accent px-2.5 text-xs font-semibold text-accent-contrast shadow-xs transition hover:bg-accent-hover"
                >
                  {t('Encerrar o dia')}
                </button>
              </div>
            </section>
          )}

          {tip && (
            <section className="border-b border-border px-3 py-3 last:border-b-0">
              <div className="flex items-center justify-between gap-2">
                <h3 className="flex items-center gap-1 text-[10px] font-bold uppercase tracking-widest text-fg-subtle">
                  <Icon name="sparkles" size={12} />
                  {t('Dica do agente')}
                </h3>
                <button
                  type="button"
                  onClick={() => setTip(null)}
                  title={t('Dispensar')}
                  aria-label={t('Dispensar dica')}
                  className="grid size-6 place-items-center rounded-md text-fg-muted transition hover:bg-surface-2 hover:text-fg"
                >
                  <Icon name="close" size={12} />
                </button>
              </div>
              {tip.category && <p className="mt-1 text-[11px] text-fg-muted">{tip.category}</p>}
              <p className="mt-1 text-xs leading-relaxed text-fg">{tip.tip}</p>
              <button
                type="button"
                onClick={() => go('/assistente')}
                className="mt-2 inline-flex text-xs font-semibold text-accent hover:underline"
              >
                {t('Abrir Assistente')}
              </button>
            </section>
          )}
        </div>
      )}
    </div>
  )
}
