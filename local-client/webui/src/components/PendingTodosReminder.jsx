import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { getPendingTodos, snoozeTodo, updateTodo } from '../api'
import { t, tf } from '../i18n'
import Icon from './Icon.jsx'
import { Button } from '../ui/index.js'

// Lembrete periódico (só na interface) de TODOs cujo horário já chegou.
export default function PendingTodosReminder() {
  const [pending, setPending] = useState({ count: 0, items: [] })
  const [dismissed, setDismissed] = useState(false)
  const navigate = useNavigate()

  useEffect(() => {
    const poll = () =>
      getPendingTodos()
        .then((p) => {
          setPending(p || { count: 0, items: [] })
          setDismissed(false) // reaparece a cada ciclo enquanto houver pendentes
        })
        .catch(() => {})
    poll()
    const id = setInterval(poll, 60000) // a cada 1 min
    return () => clearInterval(id)
  }, [])

  if (!pending.count || dismissed) return null

  const feito = async (item) => {
    try {
      await updateTodo(item.id, { done: true })
    } catch {
      /* a próxima consulta resolve */
    }
    setPending((atual) => ({
      ...atual,
      count: Math.max(0, (atual.count || 0) - 1),
      items: (atual.items || []).filter((x) => x.id !== item.id),
    }))
  }

  const snoozeAll = async () => {
    try {
      await Promise.all((pending.items || []).map((it) => snoozeTodo(it.id, 10)))
    } catch {
      /* ignore */
    }
    setPending({ count: 0, items: [] })
  }

  return (
    <div
      role="status"
      className="pointer-events-auto flex w-full flex-col gap-2 rounded-lg border border-warning/40 bg-elevated p-3 shadow-lg"
    >
      <div className="flex items-center gap-2">
        <span className="grid size-7 shrink-0 place-items-center rounded-full bg-warning-soft text-warning">
          <Icon name="calendar" size={15} />
        </span>
        <span className="min-w-0 flex-1 text-sm font-semibold text-fg">
          {tf('{n} TODO(s) para agora', { n: pending.count })}
        </span>
        <Button
          variant="ghost"
          size="sm"
          iconOnly
          aria-label={t('Dispensar')}
          title={t('Dispensar')}
          onClick={() => setDismissed(true)}
        >
          <Icon name="close" size={14} />
        </Button>
      </div>
      <div className="flex min-w-0 flex-col gap-1">
        {(pending.items || []).slice(0, 3).map((item) => (
          <div key={item.id} className="flex items-center gap-1.5 rounded border border-border bg-surface px-2 py-1">
            {item.code && <span className="shrink-0 font-mono text-xs text-fg-subtle">{item.code}</span>}
            <span className="min-w-0 flex-1 truncate text-xs text-fg">
              {item.priorityNum ? `#${item.priorityNum} ` : ''}{item.text}
            </span>
            <Button variant="ghost" size="sm" onClick={() => feito(item)}>{t('Feito')}</Button>
          </div>
        ))}
      </div>
      <div className="flex flex-wrap items-center justify-end gap-1.5">
        <Button variant="ghost" size="sm" onClick={() => setDismissed(true)}>
          {t('Dispensar')}
        </Button>
        <Button variant="secondary" size="sm" onClick={snoozeAll}>
          {t('Adiar 10min')}
        </Button>
        <Button
          size="sm"
          onClick={() => {
            setDismissed(true)
            navigate('/todos')
          }}
        >
          {t('Ver')}
        </Button>
      </div>
    </div>
  )
}
