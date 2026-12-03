import { useEffect, useMemo, useState } from 'react'
import {
  addHoliday, deleteHoliday, deleteTimeLog, getCalendar, listHolidays,
  logTime, patchTimeLog, saveCalendarSettings,
} from '../api'
import { t, tf } from '../i18n'
import Icon from '../components/Icon.jsx'
import {
  Badge, Button, Card, CardHeader, DataTable, Dialog,
  Divider, EmptyState, Field, Input, PageHeader, Progress, SectionTitle,
  Skeleton, StatCard, Toolbar, useToast,
} from '../ui'

function fmtHoras(sec) {
  const h = sec / 3600
  const txt = h.toLocaleString('pt-BR', { maximumFractionDigits: 1 })
  return `${txt}h`
}

function fmtDur(sec) {
  const h = Math.floor(sec / 3600)
  const m = Math.floor((sec % 3600) / 60)
  return h > 0 ? `${h}h${String(m).padStart(2, '0')}` : `${m}min`
}

function parseHoras(valor) {
  const n = Number(String(valor ?? '').replace(',', '.'))
  return Number.isFinite(n) && n > 0 ? Math.round(n * 3600) : 0
}

function mesAtual() {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`
}

function deslocaMes(mes, delta) {
  const [a, m] = mes.split('-').map(Number)
  const d = new Date(a, m - 1 + delta, 1)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`
}

function tituloMes(mes) {
  const [a, m] = mes.split('-').map(Number)
  const txt = new Date(a, m - 1, 1).toLocaleString('pt-BR', { month: 'long', year: 'numeric' })
  return txt.charAt(0).toUpperCase() + txt.slice(1)
}

// Segunda a domingo (padrão pt-BR); weekday do JS: dom=0.
const DIAS_SEMANA = ['Seg', 'Ter', 'Qua', 'Qui', 'Sex', 'Sáb', 'Dom']

export default function Calendario() {
  const toast = useToast()
  const [mes, setMes] = useState(mesAtual())
  const [dados, setDados] = useState(null)
  const [feriados, setFeriados] = useState([])
  const [erro, setErro] = useState('')
  const [diaSel, setDiaSel] = useState(null)
  const [excluirAberto, setExcluirAberto] = useState(null)

  // formulário de lançamento no dia
  const [horas, setHoras] = useState('')
  const [codigo, setCodigo] = useState('')
  const [nota, setNota] = useState('')
  const [salvando, setSalvando] = useState(false)
  const [editando, setEditando] = useState(null)
  const [editHoras, setEditHoras] = useState('')
  const [editNota, setEditNota] = useState('')

  // configurações
  const [metaHoras, setMetaHoras] = useState('')
  const [feriadoData, setFeriadoData] = useState('')
  const [feriadoNome, setFeriadoNome] = useState('')

  const carregar = async (m = mes) => {
    setErro('')
    try {
      const [cal, fers] = await Promise.all([getCalendar(m), listHolidays()])
      setDados(cal)
      setFeriados(fers)
      setMetaHoras(cal.targetSeconds ? String(cal.targetSeconds / 3600) : '')
    } catch (e) {
      setErro(String(e?.response?.data?.detail || e.message || e))
    }
  }

  useEffect(() => { carregar(mes) }, [mes]) // eslint-disable-line react-hooks/exhaustive-deps

  const diaDetalhado = useMemo(
    () => (dados?.days || []).find((d) => d.date === diaSel) || null,
    [dados, diaSel],
  )

  const tituloDia = (iso) => {
    const [a, m, d] = iso.split('-').map(Number)
    const txt = new Date(a, m - 1, d).toLocaleString('pt-BR', { weekday: 'long', day: 'numeric', month: 'long' })
    return txt.charAt(0).toUpperCase() + txt.slice(1)
  }

  const recarregarDia = async () => {
    await carregar()
  }

  const salvarLancamento = async () => {
    const seconds = parseHoras(horas)
    if (!seconds) return
    setSalvando(true)
    try {
      await logTime({ seconds, taskCode: codigo.trim() || undefined, note: nota, date: diaSel })
      setHoras('')
      setCodigo('')
      setNota('')
      toast?.({ title: t('Horas registradas.'), tone: 'success' })
      await recarregarDia()
    } catch (e) {
      setErro(String(e?.response?.data?.detail || e.message || e))
    } finally {
      setSalvando(false)
    }
  }

  const salvarEdicao = async (id) => {
    const seconds = parseHoras(editHoras)
    if (!seconds) return
    try {
      await patchTimeLog(id, { seconds, note: editNota })
      setEditando(null)
      toast?.({ title: t('Registro atualizado.'), tone: 'success' })
      await recarregarDia()
    } catch (e) {
      setErro(String(e?.response?.data?.detail || e.message || e))
    }
  }

  const salvarMeta = async () => {
    const n = Number(String(metaHoras).replace(',', '.'))
    if (!Number.isFinite(n) || n < 0) return
    try {
      await saveCalendarSettings({ monthlyTargetHours: n })
      toast?.({ title: t('Meta salva.'), tone: 'success' })
      await recarregarDia()
    } catch (e) {
      setErro(String(e?.response?.data?.detail || e.message || e))
    }
  }

  const adicionarFeriado = async () => {
    if (!feriadoData) return
    try {
      await addHoliday({ date: feriadoData, name: feriadoNome.trim() })
      setFeriadoData('')
      setFeriadoNome('')
      toast?.({ title: t('Feriado adicionado.'), tone: 'success' })
      await recarregarDia()
    } catch (e) {
      setErro(String(e?.response?.data?.detail || e.message || e))
    }
  }

  const primeiroDia = dados?.days?.[0]
  const inicioSemana = primeiroDia ? (new Date(`${primeiroDia.date}T12:00:00`).getDay() + 6) % 7 : 0

  const restante = (dados?.targetSeconds || 0) - (dados?.workedSeconds || 0)
  const ritmoNecessario = dados && dados.businessDaysRemaining > 0 && dados.targetSeconds
    ? Math.max(0, dados.targetSeconds - dados.workedSeconds) / dados.businessDaysRemaining
    : null

  return (
    <div className="space-y-6">
      <PageHeader
        title={t('Calendário')}
        description={t('Horas trabalhadas por dia útil neste workspace — meta do mês e ritmo diário.')}
        actions={(
          <>
            <Button variant="secondary" size="sm" onClick={() => setMes(deslocaMes(mes, -1))}>‹</Button>
            <Button variant="secondary" size="sm" onClick={() => setMes(mesAtual())}>{t('Hoje')}</Button>
            <Button variant="secondary" size="sm" onClick={() => setMes(deslocaMes(mes, 1))}>›</Button>
          </>
        )}
      />

      {erro && <div role="alert" className="rounded-md border border-danger/30 bg-danger-soft p-3 text-sm text-danger">{erro}</div>}

      {!dados ? (
        <div className="space-y-3">
          <Skeleton className="h-24 w-full" />
          <Skeleton className="h-64 w-full" />
        </div>
      ) : (
        <>
          <h2 className="text-xl font-semibold tracking-tight text-fg">{tituloMes(dados.month)}</h2>

          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard
              label={t('Meta do mês')}
              value={dados.targetSeconds ? fmtHoras(dados.targetSeconds) : '—'}
              icon={<Icon name="target" size={18} />}
            />
            <StatCard
              label={t('Trabalhado')}
              value={fmtHoras(dados.workedSeconds)}
              icon={<Icon name="check" size={18} />}
              delta={dados.targetSeconds ? {
                value: `${Math.round((dados.workedSeconds / dados.targetSeconds) * 100)}%`,
                tone: 'accent',
              } : undefined}
            />
            <StatCard
              label={restante >= 0 ? t('Restante') : t('Acima da meta')}
              value={fmtHoras(Math.abs(restante))}
              icon={<Icon name="activity" size={18} />}
              tone={restante >= 0 ? 'accent' : 'success'}
            />
            <StatCard
              label={t('Ritmo necessário')}
              value={ritmoNecessario == null ? '—' : `${fmtHoras(ritmoNecessario)}/${t('dia útil')}`}
              hint={dados.plannedPerDaySeconds
                ? tf('Planejado: {v}/{u}', { v: fmtHoras(dados.plannedPerDaySeconds), u: t('dia útil') })
                : undefined}
              icon={<Icon name="calendar" size={18} />}
              tone={ritmoNecessario != null && dados.plannedPerDaySeconds != null && ritmoNecessario > dados.plannedPerDaySeconds ? 'warning' : 'accent'}
            />
          </div>

          <div className="flex flex-wrap items-center gap-2 text-sm text-fg-muted">
            <Badge variant="accent">
              {tf('{n} dias úteis', { n: dados.businessDaysTotal })}
            </Badge>
            <span>
              {tf('{e} decorridos · {r} restantes', { e: dados.businessDaysElapsed, r: dados.businessDaysRemaining })}
            </span>
            {dados.targetSeconds > 0 && (
              <div className="min-w-48 flex-1">
                <Progress value={Math.min(100, Math.round((dados.workedSeconds / dados.targetSeconds) * 100))} />
              </div>
            )}
          </div>

          <Card padding="sm">
            <div className="grid grid-cols-7 gap-1 text-center text-xs font-semibold uppercase tracking-wide text-fg-muted">
              {DIAS_SEMANA.map((d) => <span key={d} className="py-1">{d}</span>)}
            </div>
            <div className="grid grid-cols-7 gap-1">
              {Array.from({ length: inicioSemana }).map((_, i) => <span key={`vazio-${i}`} />)}
              {dados.days.map((d) => {
                const ativo = !!d.seconds
                return (
                  <button
                    key={d.date}
                    type="button"
                    onClick={() => { setDiaSel(d.date); setEditando(null) }}
                    aria-label={`${tituloDia(d.date)}${d.seconds ? ` — ${fmtHoras(d.seconds)}` : ''}`}
                    className={[
                      'flex min-h-16 flex-col items-start gap-0.5 rounded-md border p-1.5 text-left transition sm:min-h-20',
                      d.isToday ? 'border-accent ring-2 ring-accent/25' : 'border-border',
                      d.isBusinessDay
                        ? 'bg-surface hover:border-accent/60 hover:bg-surface-2'
                        : 'bg-surface-2 text-fg-muted',
                    ].join(' ')}
                  >
                    <span className={`text-sm font-semibold tabular-nums ${d.isToday ? 'text-accent' : ''}`}>
                      {Number(d.date.slice(8, 10))}
                    </span>
                    {d.isHoliday && (
                      <span className="max-w-full truncate text-xs text-warning" title={d.holidayName}>
                        {d.holidayName || t('Feriado')}
                      </span>
                    )}
                    {ativo && (
                      <span className="font-mono text-xs tabular-nums text-fg">{fmtHoras(d.seconds)}</span>
                    )}
                  </button>
                )
              })}
            </div>
            <p className="mt-2 text-xs text-fg-muted">
              {t('Clique num dia para ver os lançamentos e registrar horas. Fins de semana e feriados ficam apagados e não contam como dias úteis.')}
            </p>
          </Card>

          <Card>
            <CardHeader
              title={t('Meta e feriados deste workspace')}
              description={t('A meta e os feriados valem só para este workspace.')}
            />
            <div className="mt-3 grid gap-4 md:grid-cols-2">
              <div>
                <Field label={t('Meta do mês (horas)')}>
                  <div className="flex items-center gap-2">
                    <Input
                      value={metaHoras}
                      onChange={(e) => setMetaHoras(e.target.value)}
                      placeholder="160"
                      inputMode="decimal"
                      className="w-28"
                    />
                    <Button size="sm" onClick={salvarMeta}>{t('Salvar')}</Button>
                  </div>
                </Field>
                <div className="mt-3">
                  <SectionTitle>{t('Adicionar feriado/folga')}</SectionTitle>
                  <div className="mt-2 flex flex-wrap items-end gap-2">
                    <Field label={t('Data')}>
                      <Input type="date" value={feriadoData} onChange={(e) => setFeriadoData(e.target.value)} className="w-40" />
                    </Field>
                    <Field label={t('Nome')}>
                      <Input
                        value={feriadoNome}
                        onChange={(e) => setFeriadoNome(e.target.value)}
                        placeholder={t('Ex.: Natal')}
                        className="w-44"
                      />
                    </Field>
                    <Button size="sm" variant="secondary" onClick={adicionarFeriado}>{t('Adicionar')}</Button>
                  </div>
                </div>
              </div>
              <div>
                <SectionTitle>{t('Feriados cadastrados')}</SectionTitle>
                {feriados.length === 0 ? (
                  <EmptyState className="py-4" title={t('Nenhum feriado cadastrado.')} />
                ) : (
                  <ul className="mt-2 max-h-48 space-y-1 overflow-y-auto">
                    {feriados.map((f) => (
                      <li key={f.id} className="flex items-center gap-2 rounded-md border border-border px-2 py-1.5 text-sm">
                        <span className="font-mono tabular-nums text-fg-muted">{f.date}</span>
                        <span className="min-w-0 flex-1 truncate">{f.name || '—'}</span>
                        <Button
                          variant="ghost"
                          size="sm"
                          iconOnly
                          aria-label={tf('Excluir {d}', { d: f.date })}
                          onClick={async () => { await deleteHoliday(f.id); await recarregarDia() }}
                        >
                          <Icon name="close" size={13} />
                        </Button>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          </Card>
        </>
      )}

      <Dialog
        open={!!diaSel}
        onOpenChange={(v) => { if (!v) { setDiaSel(null); setEditando(null) } }}
        title={diaSel ? tituloDia(diaSel) : ''}
        description={diaDetalhado?.isBusinessDay
          ? t('Dia útil — os lançamentos contam no ritmo do mês.')
          : t('Fora de dia útil — o lançamento entra no total, mas o dia não conta no ritmo.')}
      >
        {diaDetalhado && (
          <div className="space-y-4">
            <div>
              {diaDetalhado.logs.length === 0 && (
                <EmptyState className="py-4" title={t('Sem lançamentos neste dia.')} />
              )}
              <ul className="space-y-1.5">
                {diaDetalhado.logs.map((l) => (
                  <li key={l.id} className="rounded-md border border-border p-2">
                    {editando === l.id ? (
                      <div className="flex flex-wrap items-end gap-2">
                        <Field label={t('Horas')}>
                          <Input value={editHoras} onChange={(e) => setEditHoras(e.target.value)} inputMode="decimal" className="w-24" />
                        </Field>
                        <Field label={t('Nota')} className="min-w-40 flex-1">
                          <Input value={editNota} onChange={(e) => setEditNota(e.target.value)} />
                        </Field>
                        <Button size="sm" onClick={() => salvarEdicao(l.id)}>{t('Salvar')}</Button>
                        <Button size="sm" variant="ghost" onClick={() => setEditando(null)}>{t('Cancelar')}</Button>
                      </div>
                    ) : (
                      <div className="flex items-center gap-2 text-sm">
                        <span className="font-mono font-semibold tabular-nums">{fmtDur(l.seconds)}</span>
                        {l.taskCode && <Badge variant="outline">{l.taskCode}</Badge>}
                        <span className="min-w-0 flex-1 truncate text-fg-muted">{l.note || '—'}</span>
                        <Button
                          variant="ghost" size="sm" iconOnly aria-label={t('Editar')}
                          onClick={() => { setEditando(l.id); setEditHoras(String((l.seconds / 3600).toFixed(2)).replace('.', ',')); setEditNota(l.note || '') }}
                        >
                          <Icon name="edit" size={13} />
                        </Button>
                        <Button
                          variant="ghost" size="sm" iconOnly aria-label={t('Excluir')}
                          onClick={async () => { await deleteTimeLog(l.id); await recarregarDia() }}
                        >
                          <Icon name="close" size={13} />
                        </Button>
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            </div>

            <Divider />

            <div>
              <SectionTitle>{t('Registrar horas neste dia')}</SectionTitle>
              <div className="mt-2 grid gap-2 sm:grid-cols-[7rem_1fr]">
                <Field label={t('Horas (ex.: 6,5)')}>
                  <Input value={horas} onChange={(e) => setHoras(e.target.value)} placeholder="6,5" inputMode="decimal" />
                </Field>
                <Field label={t('Tarefa (opcional)')}>
                  <Input value={codigo} onChange={(e) => setCodigo(e.target.value)} placeholder={t('Ex.: PROJ-1')} />
                </Field>
              </div>
              <Field label={t('Nota (opcional)')} className="mt-2">
                <Input value={nota} onChange={(e) => setNota(e.target.value)} />
              </Field>
              <div className="mt-2 flex justify-end">
                <Button size="sm" loading={salvando} onClick={salvarLancamento}>{t('Registrar')}</Button>
              </div>
            </div>
          </div>
        )}
      </Dialog>
    </div>
  )
}
