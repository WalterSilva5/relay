import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { getPendingTodos, snoozeTodo, TODOS_CHANGED_EVENT, updateTodo } from '../api'
import { t, tf } from '../i18n'
import Icon from './Icon.jsx'
import { NotificationAction, NotificationCard } from '../ui/index.js'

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
    window.addEventListener(TODOS_CHANGED_EVENT, poll)
    return () => {
      clearInterval(id)
      window.removeEventListener(TODOS_CHANGED_EVENT, poll)
    }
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
    <NotificationCard
      tone="warning"
      icon={<Icon name="calendar" size={16} />}
      title={tf('{n} TODO(s) para agora', { n: pending.count })}
      onClose={() => setDismissed(true)}
      closeLabel={t('Dispensar')}
      actions={[
        {
          label: t('Dispensar'),
          variant: 'ghost',
          onClick: () => setDismissed(true),
        },
        {
          label: t('Adiar 10min'),
          variant: 'secondary',
          onClick: snoozeAll,
        },
        {
          label: t('Ver'),
          variant: 'primary',
          onClick: () => {
            setDismissed(true)
            navigate('/todos')
          },
        },
      ]}
    >
      <div className="flex min-w-0 flex-col gap-1">
        {(pending.items || []).slice(0, 3).map((item) => (
          <div key={item.id} className="flex items-center gap-1.5 rounded-md border border-notify-border bg-notify-2 px-2 py-1">
            {item.code && <span className="shrink-0 font-mono text-xs text-notify-muted">{item.code}</span>}
            <span className="min-w-0 flex-1 truncate text-xs text-notify-fg">
              {item.priorityNum ? `#${item.priorityNum} ` : ''}{item.text}
            </span>
            <NotificationAction onClick={() => feito(item)}>{t('Feito')}</NotificationAction>
          </div>
        ))}
      </div>
    </NotificationCard>
  )
}
