import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import Icon from '../components/Icon.jsx'
import { getCalendar, logTime } from '../api'
import { t, tf } from '../i18n'
import { Button } from '../ui/index.js'
import { useToast } from '../ui/index.js'

// Relógio diário: fica no menu (persiste entre páginas) e acompanha as horas
// de hoje contra a meta do dia (ritmo necessário do Calendário).
// - Iniciar/Pausar, ajuste manual (±15min/±1h), registrar como TimeLog.
// - Ao atingir a meta: toast + alerta sonoro (Web Audio, sem arquivo).
// - O estado sobrevive a reloads (localStorage); zera a cada dia.

const STORE_KEY = 'relay-daytimer'
const ALERT_KEY = 'relay-daytimer-alertado'

function hojeISO() {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

function mesAtual() {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`
}

function carregaEstado() {
  const hoje = hojeISO()
  try {
    const raw = JSON.parse(localStorage.getItem(STORE_KEY) || 'null')
    if (raw && raw.date === hoje) {
      return { accumulated: Number(raw.accumulated) || 0, startedAt: raw.startedAt || null }
    }
  } catch { /* estado corrompido: recomeça */ }
  return { accumulated: 0, startedAt: null }
}

function salvaEstado(accumulated, startedAt) {
  try {
    localStorage.setItem(STORE_KEY, JSON.stringify({ date: hojeISO(), accumulated, startedAt }))
  } catch { /* modo privado */ }
}

function jaAlertouHoje() {
  try {
    return localStorage.getItem(ALERT_KEY) === hojeISO()
  } catch {
    return true
  }
}

function marcaAlertaHoje() {
  try {
    localStorage.setItem(ALERT_KEY, hojeISO())
  } catch { /* modo privado */ }
}

// Toca um alerta sonoro (3 bipes) sem depender de arquivo de áudio.
export function tocaAlerta(vezes = 3) {
  try {
    const Ctx = window.AudioContext || window.webkitAudioContext
    if (!Ctx) return false
    const ctx = new Ctx()
    if (ctx.state === 'suspended') void ctx.resume()
    const t0 = ctx.currentTime
    for (let i = 0; i < vezes; i += 1) {
      const osc = ctx.createOscillator()
      const ganho = ctx.createGain()
      osc.type = 'sine'
      osc.frequency.value = 880
      const ini = t0 + i * 0.35
      ganho.gain.setValueAtTime(0.0001, ini)
      ganho.gain.exponentialRampToValueAtTime(0.4, ini + 0.02)
      ganho.gain.exponentialRampToValueAtTime(0.0001, ini + 0.3)
      osc.connect(ganho)
      ganho.connect(ctx.destination)
      osc.start(ini)
      osc.stop(ini + 0.32)
    }
    setTimeout(() => { ctx.close().catch(() => {}) }, vezes * 350 + 600)
    return true
  } catch {
    return false
  }
}

function fmtRelogio(sec) {
  const s = Math.max(0, Math.floor(sec))
  const h = String(Math.floor(s / 3600)).padStart(2, '0')
  const m = String(Math.floor((s % 3600) / 60)).padStart(2, '0')
  const r = String(s % 60).padStart(2, '0')
  return `${h}:${m}:${r}`
}

function fmtHoras(sec) {
  const txt = (sec / 3600).toLocaleString('pt-BR', { maximumFractionDigits: 1 })
  return `${txt}h`
}

export default function DayTimer({ rail }) {
  const nav = useNavigate()
  const toast = useToast()
  const [accumulated, setAccumulated] = useState(() => carregaEstado().accumulated)
  const [startedAt, setStartedAt] = useState(() => carregaEstado().startedAt)
  const [agora, setAgora] = useState(() => Date.now())
  const [metaDia, setMetaDia] = useState(null)
  const [feitoHoje, setFeitoHoje] = useState(0)
  const [semMeta, setSemMeta] = useState(false)
  const alertouRef = useRef(jaAlertouHoje())

  const rodando = startedAt != null
  const decorrido = accumulated + (rodando ? Math.max(0, (agora - startedAt) / 1000) : 0)
  const totalDia = feitoHoje + decorrido
  const bateu = metaDia != null && totalDia >= metaDia

  const carregarMeta = useCallback(async () => {
    try {
      const cal = await getCalendar(mesAtual())
      const req = cal.requiredPerDaySeconds
      const plan = cal.plannedPerDaySeconds
      const quota = (req != null && req > 0) ? req : plan
      const hoje = cal.days?.find((d) => d.isToday)
      setMetaDia(quota || null)
      setFeitoHoje(hoje?.seconds || 0)
      setSemMeta(!quota)
    } catch {
      /* sem API: o relógio conta sem meta */
    }
  }, [])

  useEffect(() => {
    carregarMeta()
    const id = setInterval(carregarMeta, 60000)
    return () => clearInterval(id)
  }, [carregarMeta])

  // Tique do cronômetro + disparo único do alerta ao bater a meta.
  useEffect(() => {
    if (!rodando) return undefined
    const id = setInterval(() => setAgora(Date.now()), 1000)
    return () => clearInterval(id)
  }, [rodando])

  useEffect(() => {
    if (rodando && metaDia != null && totalDia >= metaDia && !alertouRef.current) {
      alertouRef.current = true
      marcaAlertaHoje()
      toast?.({ title: t('Meta do dia atingida!'), tone: 'success' })
      tocaAlerta(3)
    }
  }, [rodando, metaDia, totalDia, toast])

  const iniciar = () => {
    const ini = Date.now()
    setStartedAt(ini)
    salvaEstado(accumulated, ini)
  }

  const pausar = () => {
    const novo = accumulated + Math.max(0, (Date.now() - (startedAt || Date.now())) / 1000)
    setAccumulated(novo)
    setStartedAt(null)
    salvaEstado(novo, null)
  }

  const ajustar = (segundos) => {
    const novo = Math.max(0, accumulated + segundos)
    if (rodando) {
      // Reancora o início para o visor refletir o ajuste na hora.
      const ini = Date.now()
      setAccumulated(novo)
      setStartedAt(ini)
      salvaEstado(novo, ini)
    } else {
      setAccumulated(novo)
      salvaEstado(novo, null)
    }
  }

  const registrar = async () => {
    const sec = Math.round(decorrido)
    if (sec <= 0) return
    try {
      await logTime({ seconds: sec, note: t('Relógio diário') })
      setAccumulated(0)
      setStartedAt(null)
      salvaEstado(0, null)
      toast?.({ title: t('Horas registradas no dia.'), tone: 'success' })
      carregarMeta()
    } catch {
      /* erro de rede: mantém o tempo para tentar de novo */
    }
  }

  if (rail) {
    return (
      <button
        type="button"
        onClick={rodando ? pausar : iniciar}
        title={rodando ? t('Pausar relógio') : t('Iniciar relógio')}
        aria-label={rodando ? t('Pausar relógio') : t('Iniciar relógio')}
        className={`relative mx-auto grid size-10 place-items-center rounded-md border transition ${
          rodando
            ? 'border-danger bg-danger text-white'
            : 'border-border bg-surface text-fg-muted hover:border-accent hover:text-accent'
        }`}
      >
        <Icon name={rodando ? 'pause' : 'play'} size={16} />
        {rodando && (
          <span className="absolute -right-0.5 -top-0.5 size-2.5 animate-pulse rounded-full bg-danger" aria-hidden="true" />
        )}
      </button>
    )
  }

  return (
    <div className="rounded-lg border border-border bg-surface p-3">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-bold uppercase tracking-wide text-fg-muted">{t('Relógio do dia')}</span>
        {metaDia != null && (
          <span className="font-mono text-xs tabular-nums text-fg-muted">
            {fmtHoras(totalDia)} / {fmtHoras(metaDia)}
          </span>
        )}
      </div>

      <div className="mt-1 font-mono text-2xl font-bold tabular-nums tracking-tight text-fg">
        {fmtRelogio(decorrido)}
      </div>

      {metaDia != null && (
        <div
          className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-border/60"
          role="progressbar"
          aria-valuenow={Math.min(100, Math.round((totalDia / metaDia) * 100))}
          aria-valuemin={0}
          aria-valuemax={100}
        >
          <div
            className={`h-full rounded-full transition-[width] ${bateu ? 'bg-success' : 'bg-accent'}`}
            style={{ width: `${Math.min(100, (totalDia / metaDia) * 100)}%` }}
          />
        </div>
      )}
      {semMeta && (
        <p className="mt-2 text-xs text-fg-muted">
          {t('Sem meta: defina no ')}
          <button type="button" className="text-accent hover:underline" onClick={() => nav('/calendario')}>
            {t('Calendário')}
          </button>
          .
        </p>
      )}

      <div className="mt-2 flex flex-wrap items-center gap-1.5">
        {!rodando
          ? <Button size="sm" onClick={iniciar}><Icon name="play" size={14} /> {t('Iniciar')}</Button>
          : <Button size="sm" variant="secondary" onClick={pausar}><Icon name="pause" size={14} /> {t('Pausar')}</Button>}
        <Button size="sm" variant="ghost" onClick={registrar} title={t('Salvar o tempo corrido no dia de hoje')}>
          {t('Registrar')}
        </Button>
      </div>

      <div className="mt-1.5 flex flex-wrap items-center gap-1">
        {[[-3600, '−1h'], [-900, '−15m'], [900, '+15m'], [3600, '+1h']].map(([s, rotulo]) => (
          <Button key={rotulo} size="sm" variant="ghost" className="px-1.5" title={tf('Ajustar {v}', { v: rotulo })} onClick={() => ajustar(s)}>
            <span className="font-mono text-xs">{rotulo}</span>
          </Button>
        ))}
        <Button
          size="sm"
          variant="ghost"
          iconOnly
          aria-label={t('Testar som do alerta')}
          title={t('Testar som do alerta')}
          onClick={() => tocaAlerta(2)}
        >
          <Icon name="som" size={14} />
        </Button>
      </div>
    </div>
  )
}
