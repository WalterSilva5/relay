import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { getTodayDue, snoozeTodayItem, updateTodayItem } from '../api'
import { t, tf } from '../i18n'
import Icon from './Icon.jsx'
import { Button } from '../ui'

// Lembrete dos itens "Para Hoje" com horário já chegado: aviso no app com
// "Feito" e "Adiar 10min". A notificação do sistema é enviada pelo sidecar.
const INTERVALO_MS = 30000

export default function TodayReminders() {
  const [itens, setItens] = useState([])
  const nav = useNavigate()

  useEffect(() => {
    const poll = () => getTodayDue().then((d) => setItens(d.items || [])).catch(() => {})
    poll()
    const id = setInterval(poll, INTERVALO_MS)
    return () => clearInterval(id)
  }, [])

  if (!itens.length) return null

  const feito = async (item) => {
    try {
      await updateTodayItem(item.id, { done: true })
    } catch {
      /* próxima consulta resolve */
    }
    setItens((atual) => atual.filter((x) => x.id !== item.id))
  }

  const adiar = async (item) => {
    try {
      await snoozeTodayItem(item.id, 10)
    } catch {
      /* próxima consulta resolve */
    }
    setItens((atual) => atual.filter((x) => x.id !== item.id))
  }

  return (
    <div
      role="status"
      className="fixed bottom-4 left-1/2 z-40 flex w-96 max-w-[calc(100vw_-_2rem)] -translate-x-1/2 flex-col gap-2 rounded-lg border border-warning/40 bg-elevated p-3 shadow-lg"
    >
      <div className="flex items-center gap-2">
        <span className="grid size-7 shrink-0 place-items-center rounded-full bg-warning-soft text-warning">
          <Icon name="calendar" size={15} />
        </span>
        <span className="min-w-0 flex-1 text-sm font-semibold text-fg">
          {tf('Para Hoje · {n} lembrete(s)', { n: itens.length })}
        </span>
        <Button variant="ghost" size="sm" onClick={() => nav('/para-hoje')}>{t('Ver')}</Button>
      </div>
      <div className="space-y-1.5">
        {itens.slice(0, 4).map((item) => (
          <div key={item.id} className="flex flex-wrap items-center gap-1.5 rounded-md border border-border bg-surface px-2 py-1">
            <span className="text-xs font-semibold tabular-nums text-warning">{item.time}</span>
            <span className="min-w-0 flex-1 truncate text-sm text-fg">{item.text}</span>
            <Button variant="secondary" size="sm" onClick={() => feito(item)}>{t('Feito')}</Button>
            <Button variant="ghost" size="sm" onClick={() => adiar(item)}>{t('Adiar 10min')}</Button>
          </div>
        ))}
      </div>
    </div>
  )
}
