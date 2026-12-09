import { useEffect, useRef, useState } from 'react'
import { apiError, closeDay, getDayClosing } from '../api'
import { t, tf } from '../i18n'
import { Button, Dialog, useToast } from '../ui'

// Lembrete de encerramento: após as 18h, a cada 10 minutos, até confirmar.
// A notificação do sistema (notify-send) é enviada pelo sidecar; este diálogo
// é a confirmação dentro do app. Cancelar só adia por 10 minutos.
const CHAVE_ULTIMO = 'relay.dayclosing.last'
const INTERVALO_MS = 10 * 60 * 1000
const HORA_PADRAO = 18

export default function DayClosingDialog() {
  const [aberto, setAberto] = useState(false)
  const [estado, setEstado] = useState(null)
  const [salvando, setSalvando] = useState(false)
  const abertoRef = useRef(false)
  const toast = useToast()

  useEffect(() => {
    abertoRef.current = aberto
  }, [aberto])

  useEffect(() => {
    let vivo = true
    const verificar = async () => {
      const agora = new Date()
      if (agora.getHours() < HORA_PADRAO) return
      if (abertoRef.current) return
      let ultimo = 0
      try {
        ultimo = Number(sessionStorage.getItem(CHAVE_ULTIMO) || 0)
      } catch {
        /* sem storage */
      }
      if (ultimo && Date.now() - ultimo < INTERVALO_MS) return
      try {
        const st = await getDayClosing()
        if (!vivo || st.closed) return
        if (new Date().getHours() < (st.startHour ?? HORA_PADRAO)) return
        try {
          sessionStorage.setItem(CHAVE_ULTIMO, String(Date.now()))
        } catch {
          /* sem storage */
        }
        setEstado(st)
        setAberto(true)
      } catch {
        /* API indisponível: tenta no próximo ciclo */
      }
    }
    verificar()
    const timer = setInterval(verificar, 30000)
    return () => {
      vivo = false
      clearInterval(timer)
    }
  }, [])

  const adiar = () => {
    try {
      sessionStorage.setItem(CHAVE_ULTIMO, String(Date.now()))
    } catch {
      /* sem storage */
    }
    setAberto(false)
  }

  const confirmar = async () => {
    setSalvando(true)
    try {
      await closeDay()
      toast?.({ title: t('Dia encerrado. Bons descansos.'), tone: 'success' })
      setAberto(false)
    } catch (e) {
      toast?.({ title: apiError(e), tone: 'danger' })
    } finally {
      setSalvando(false)
    }
  }

  return (
    <Dialog
      open={aberto}
      onOpenChange={(v) => {
        if (!v) adiar()
      }}
      title={t('Encerrar o dia')}
    >
      <div className="space-y-3">
        <p className="text-sm text-fg">
          {tf('Já passou das {hora}h. Encerre o dia para parar os lembretes.', {
            hora: estado?.startHour ?? HORA_PADRAO,
          })}
        </p>
        <p className="text-xs text-fg-muted">
          {t('Os lembretes voltam a cada 10 minutos enquanto o dia não for encerrado.')}
        </p>
        <div className="flex flex-wrap items-center justify-end gap-2">
          <Button variant="ghost" onClick={adiar} disabled={salvando}>
            {t('Continuar trabalhando')}
          </Button>
          <Button onClick={confirmar} loading={salvando} disabled={salvando}>
            {t('Encerrar o dia')}
          </Button>
        </div>
      </div>
    </Dialog>
  )
}
