import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { dismissReminder, getDueReminders } from '../api'
import { t, tf } from '../i18n'
import Icon from './Icon.jsx'
import { Button } from '../ui/index.js'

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
        <div
          key={item.id}
          role="status"
          className="pointer-events-auto flex w-full flex-col gap-2 rounded-lg border border-info/40 bg-elevated p-3 shadow-lg"
        >
          <div className="flex items-center gap-2">
            <span className="grid size-7 shrink-0 place-items-center rounded-full bg-info-soft text-info">
              <Icon name="calendar" size={15} />
            </span>
            <span className="min-w-0 flex-1 truncate text-sm font-semibold text-fg">
              {item.title}
              <span className="ml-1 font-normal text-fg-muted">· {item.time}</span>
            </span>
            <Button
              variant="ghost"
              size="sm"
              iconOnly
              aria-label={t('Dispensar')}
              title={t('Dispensar')}
              onClick={() => dispensar(item.id)}
            >
              <Icon name="close" size={14} />
            </Button>
          </div>
          {item.message && <p className="text-sm leading-relaxed text-fg-muted">{item.message}</p>}
          <div className="rounded-md border border-border bg-surface-2 px-2 py-1.5 text-xs text-fg-muted">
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
                  <li key={td.id} className="truncate text-fg">
                    <span className="font-mono text-fg-subtle">{td.code}</span>
                    {td.priorityNum ? ` · #${td.priorityNum}` : ''} · {td.text}
                  </li>
                ))}
              </ul>
            )}
          </div>
          <div className="flex flex-wrap items-center justify-end gap-1.5">
            <Button variant="ghost" size="sm" onClick={() => dispensar(item.id)}>
              {t('Dispensar')}
            </Button>
            <Button size="sm" onClick={() => navigate('/todos?tab=hoje')}>
              {t('Abrir TODOs')}
            </Button>
          </div>
        </div>
      ))}
    </>
  )
}
