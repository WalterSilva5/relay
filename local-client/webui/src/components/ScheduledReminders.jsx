import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { dismissReminder, getDueReminders } from '../api'
import { t, tf } from '../i18n'
import Icon from './Icon.jsx'
import { NotificationAction, NotificationCard } from '../ui/index.js'

// Lembretes por horário (almoço, finalização do dia, etc.) com o resumo dos
// TODOs de hoje. O sistema também notifica (thread no sidecar); aqui é o card
// no app, que fica até o usuário dispensar.
export default function ScheduledReminders() {
  const [dados, setDados] = useState({ items: [], todos: null })
  const navigate = useNavigate()

  useEffect(() => {
    let vivo = true
    const load = () => getDueReminders()
      .then((d) => { if (vivo && d) setDados(d) })
      .catch(() => {})
    load()
    const id = setInterval(load, 30000)
    return () => { vivo = false; clearInterval(id) }
  }, [])

  const dispensar = async (id) => {
    try {
      await dismissReminder(id)
    } catch {
      /* a próxima consulta resolve */
    }
    setDados((atual) => ({
      ...atual,
      items: (atual.items || []).filter((i) => i.id !== id),
    }))
  }

  const itens = dados.items || []
  const todos = dados.todos || {}
  if (!itens.length) return null

  return (
    <>
      {itens.map((item) => (
        <NotificationCard
          key={item.id}
          tone="info"
          icon={<Icon name="calendar" size={16} />}
          title={item.title}
          subtitle={item.time}
          onClose={() => dispensar(item.id)}
          closeLabel={t('Dispensar')}
          actions={(
            <>
              <NotificationAction onClick={() => dispensar(item.id)}>
                {t('Dispensar')}
              </NotificationAction>
              <NotificationAction variant="primary" onClick={() => navigate('/todos?tab=hoje')}>
                {t('Abrir TODOs')}
              </NotificationAction>
            </>
          )}
        >
          {item.message && <p className="text-sm leading-relaxed text-notify-muted">{item.message}</p>}
          <div className="rounded-md border border-notify-border bg-notify-2 px-2 py-1.5 text-xs text-notify-muted">
            <p>
              {tf('{open} TODO(s) aberto(s) hoje · {overdue} vencido(s) · {done} feito(s)', {
                open: todos.open ?? 0,
                overdue: todos.overdue ?? 0,
                done: todos.done ?? 0,
              })}
            </p>
            {(todos.items || []).length > 0 && (
              <ul className="mt-1 space-y-0.5">
                {(todos.items || []).slice(0, 3).map((td) => (
                  <li key={td.id} className="truncate text-notify-fg">
                    <span className="font-mono text-notify-muted">{td.code}</span>
                    {td.priorityNum ? ` · #${td.priorityNum}` : ''} · {td.text}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </NotificationCard>
      ))}
    </>
  )
}
