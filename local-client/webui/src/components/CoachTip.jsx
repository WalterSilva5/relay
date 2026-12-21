import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { getCoachConfig, getCoachTip } from '../api'
import { t } from '../i18n'
import Icon from './Icon.jsx'
import { NotificationAction, NotificationCard } from '../ui/index.js'

// Coach proativo: busca uma dica curta e acionável do agente ao longo do dia
// (a mesma do desktop) e a exibe num painel não intrusivo no canto inferior.
export default function CoachTip() {
  const [tip, setTip] = useState(null) // { tip, category }
  const [dismissed, setDismissed] = useState(false)
  const navigate = useNavigate()
  const timerRef = useRef(null)
  const recentRef = useRef([])

  useEffect(() => {
    let cancelled = false

    const fetchTip = async () => {
      try {
        const data = await getCoachTip()
        const text = (data && data.tip ? String(data.tip) : '').trim()
        if (cancelled || !text) return
        if (recentRef.current.includes(text)) return // evita repetir a mesma dica
        recentRef.current = [...recentRef.current, text].slice(-5)
        setTip({ tip: text, category: (data.category || '').trim() })
        setDismissed(false)
      } catch {
        /* sem provedor / erro: silencioso */
      }
    }

    const schedule = async () => {
      let intervalMin = 90
      let enabled = true
      try {
        const cfg = await getCoachConfig()
        enabled = cfg?.enabled !== false
        intervalMin = Math.max(15, Number(cfg?.interval_min) || 90)
      } catch {
        /* usa defaults */
      }
      if (cancelled || !enabled) return
      // Primeira dica pouco depois de abrir; depois no intervalo configurado.
      const first = setTimeout(fetchTip, 90000)
      timerRef.current = setInterval(fetchTip, intervalMin * 60000)
      return () => clearTimeout(first)
    }

    const cleanupFirst = schedule()
    return () => {
      cancelled = true
      if (timerRef.current) clearInterval(timerRef.current)
      Promise.resolve(cleanupFirst).then((fn) => typeof fn === 'function' && fn())
    }
  }, [])

  if (!tip || dismissed) return null

  return (
    <NotificationCard
      tone="accent"
      icon={<Icon name="sparkles" size={16} />}
      title={t('Dica do agente')}
      subtitle={tip.category || null}
      onClose={() => setDismissed(true)}
      closeLabel={t('Dispensar')}
      actions={(
        <>
          <NotificationAction onClick={() => setDismissed(true)}>
            {t('Dispensar')}
          </NotificationAction>
          <NotificationAction
            variant="secondary"
            onClick={() => {
              setDismissed(true)
              navigate('/todos?tab=hoje')
            }}
          >
            {t('Abrir TODOs')}
          </NotificationAction>
          <NotificationAction
            variant="primary"
            onClick={() => {
              setDismissed(true)
              navigate('/assistente')
            }}
          >
            {t('Abrir Assistente')}
          </NotificationAction>
        </>
      )}
    >
      <p className="text-sm leading-relaxed text-notify-muted">{tip.tip}</p>
    </NotificationCard>
  )
}
