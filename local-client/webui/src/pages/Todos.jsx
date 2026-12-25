import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  addTodo, deleteTodo, genDailyReport, getDaily, getDailyActivity, getTodayGoal, getTodayItems, getTodos,
  saveDaily, TODOS_REFRESH_EVENT, updateTodo,
} from '../api'
import { t, tf } from '../i18n'
import { isoLocal } from '../dateutil.js'
import Icon from '../components/Icon'
import ParaHoje from './ParaHoje.jsx'
import PriorityInput from '../components/PriorityInput.jsx'
import TodoDetailsDialog from '../components/TodoDetailsDialog.jsx'
import { dueTone, priorityCardClass } from '../todoVisual.js'
import {
  Button, Card, CardHeader, Checkbox, DataTable, EmptyState, Input, PageHeader,
  Select, Skeleton, StatCard, Tabs, Textarea, Toolbar, useToast,
} from '../ui'

const RECURRENCES = [
  ['NONE', 'Não repete'],
  ['DAILY', 'Diária'],
  ['WEEKLY', 'Semanal'],
  ['MONTHLY', 'Mensal'],
]

// ISO local (sem fuso) para os inputs de data/hora (também usados para exibir)
function toLocalInput(iso) {
  if (!iso) return ''
  const d = new Date(iso)
  const pad = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}

function toLocalDate(iso) {
  return toLocalInput(iso).slice(0, 10)
}

function toLocalTime(iso) {
  return toLocalInput(iso).slice(11, 16)
}

function hojeLocal() {
  return toLocalInput(new Date().toISOString()).slice(0, 10)
}

// completed_at é salvo em UTC sem fuso; interpreta como UTC quando necessário
function timestampIso(iso) {
  if (!iso) return null
  const temFuso = /Z$|[+-]\d{2}:?\d{2}$/.test(iso)
  const ms = new Date(temFuso ? iso : `${iso}Z`).getTime()
  return Number.isFinite(ms) ? ms : null
}

function fmtWhen(iso) {
  if (!iso) return ''
  const d = new Date(iso)
  if (isNaN(d.getTime())) return ''
  return d.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })
}

function NotaDoDia() {
  const [date, setDate] = useState(isoLocal())
  const [body, setBody] = useState('')
  const [report, setReport] = useState('')
  const [activity, setActivity] = useState([])
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const [generating, setGenerating] = useState(false)
  const { toast } = useToast()

  function load(d) {
    setError('')
    Promise.all([getDaily(d), getDailyActivity(d)])
      .then(([daily, acts]) => {
        setBody(daily?.body || '')
        setReport(daily?.report || '')
        setActivity(Array.isArray(acts) ? acts : [])
      })
      .catch((e) => setError(String(e.message || e)))
  }

  useEffect(() => {
    load(date)
  }, [date])

  function onSave() {
    setError('')
    setSaving(true)
    saveDaily(date, body)
      .then(() => toast?.({ title: t('Salvo'), description: t('Nota do dia'), tone: 'success' }))
      .catch((e) => setError(String(e.message || e)))
      .finally(() => setSaving(false))
  }

  function onGenerate() {
    setError('')
    setGenerating(true)
    genDailyReport(date)
      .then((r) => {
        setReport(r?.report || '')
        toast?.({ title: t('Salvo'), description: t('Relatório do dia'), tone: 'success' })
        load(date)
      })
      .catch((e) => setError(String(e.message || e)))
      .finally(() => setGenerating(false))
  }

  return (
    <div className="space-y-4">
      {error && (
        <div role="alert" className="rounded-md border border-danger/30 bg-danger-soft px-3 py-2 text-sm text-danger">
          {error}
        </div>
      )}

      <div className="w-full sm:w-40">
        <Input
          type="date"
          value={date}
          aria-label={t('Data')}
          onChange={(e) => setDate(e.target.value)}
        />
      </div>

      <Card>
        <CardHeader title={t('Nota do dia')} />
        <div className="mt-3 space-y-3">
          <Textarea
            value={body}
            onChange={(e) => setBody(e.target.value)}
            placeholder={t('Escreva sua nota em markdown...')}
            rows={12}
            aria-label={t('Nota do dia')}
          />
          <div className="flex flex-wrap gap-2">
            <Button onClick={onSave} loading={saving}>
              {saving ? t('Salvando...') : t('Salvar')}
            </Button>
            <Button variant="secondary" onClick={onGenerate} loading={generating}>
              {generating ? t('Gerando...') : t('Gerar relatório do dia')}
            </Button>
          </div>
        </div>
      </Card>

      {report && (
        <Card>
          <CardHeader title={t('Relatório do dia')} />
          <div className="mt-3 whitespace-pre-wrap text-base text-fg">{report}</div>
        </Card>
      )}

      <Card>
        <CardHeader title={t('Atividade do dia')} />

        {activity.length === 0 ? (
          <EmptyState
            icon={<Icon name="activity" size={20} />}
            title={t('Nenhuma atividade.')}
          />
        ) : (
          <ul className="mt-3 divide-y divide-border">
            {activity.map((a, i) => (
              <li key={a.id ?? i} className="flex items-baseline gap-3 py-2">
                <span className="w-12 shrink-0 text-xs tabular-nums text-fg-muted">
                  {fmtWhen(a.createdAt)}
                </span>
                <span className="min-w-0 text-sm text-fg">
                  <span className="font-semibold">{a.action}</span>
                  {a.detail ? ` — ${a.detail}` : ''}
                </span>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  )
}

const TABS = ['todos', 'hoje', 'nota']
const CACHE_TODAY_KEY = 'relay.todaySnapshot'
const CACHE_GOAL_KEY = 'relay.dayGoal'

function lerCacheDodia(chave) {
  try {
    const bruto = JSON.parse(localStorage.getItem(chave) || 'null')
    if (bruto && bruto.date === hojeLocal()) return bruto
  } catch { /* sem cache */ }
  return null
}

function gravarCacheDoDia(chave, valor) {
  try {
    if (valor && valor.date === hojeLocal()) localStorage.setItem(chave, JSON.stringify(valor))
    else localStorage.removeItem(chave)
  } catch { /* sem storage */ }
}

function ordenarPorPrioridade(a, b) {
  const pa = a.priorityNum ?? 9999
  const pb = b.priorityNum ?? 9999
  if (pa !== pb) return pa - pb
  const ta = a.time || '99:99'
  const tb = b.time || '99:99'
  if (ta !== tb) return ta.localeCompare(tb)
  return (a.id ?? 0) - (b.id ?? 0)
}

function limparTituloObjetivo(texto) {
  let s = String(texto || '').trim()
  // tira prefixos de etiqueta/código do card para soar como objetivo do dia
  s = s.replace(/^(?:\[[^\]]+\]\s*)+/, '')
  s = s.replace(/^[A-Z]{2,}-\d+\s+/, '')
  if (/^[A-ZÁÉÍÓÚÂÊÔÃÕÇ][a-záéíóúâêôãõç]/.test(s)) {
    s = s[0].toLowerCase() + s.slice(1)
  }
  return s
}

function textoObjetivo(itens) {
  if (!itens.length) return ''
  const clausulas = itens.map((item, i) => {
    const texto = limparTituloObjetivo(item.text)
    let quando
    if (itens.length === 1) quando = ' no decorrer do dia'
    else if (i === 0) quando = ' no início do dia'
    else if (i === itens.length - 1) quando = ' no decorrer do dia'
    else quando = ' na sequência'
    return `${texto}${quando}`
  })
  const frase = clausulas.length === 1
    ? clausulas[0]
    : `${clausulas.slice(0, -1).join(', ')} e ${clausulas[clausulas.length - 1]}`
  return `${frase.charAt(0).toUpperCase()}${frase.slice(1)}.`
}

function resumoDoDia(hoje) {
  const itens = hoje?.items || []
  const anteriores = hoje?.pendingPrevious || []
  const abertos = itens.filter((i) => !i.done)
  const fechados = itens.filter((i) => i.done)
  const agora = new Date().toTimeString().slice(0, 5)
  const atrasadosHoje = abertos.filter((i) => i.time && i.time <= agora)
  const atrasados = anteriores.length + atrasadosHoje.length
  const abertosOrdenados = [...abertos].sort(ordenarPorPrioridade)

  let objetivo = ''
  if (!itens.length) {
    objetivo = t('Nenhum TODO para hoje ainda — monte o plano na aba Para Hoje.')
  } else if (!abertos.length) {
    objetivo = tf('Todos os {n} TODOs de hoje foram concluídos. Dia livre para o próximo foco.', { n: itens.length })
  } else {
    // Texto simples: os 3 TODOs mais prioritários de hoje em sequência.
    objetivo = textoObjetivo(abertosOrdenados.slice(0, 3))
  }

  return {
    objetivo,
    atrasados,
    abertos: abertos.length,
    fechados: fechados.length,
    total: itens.length,
    pct: itens.length ? Math.round((fechados.length / itens.length) * 100) : 0,
  }
}

export default function Todos() {
  const [searchParams, setSearchParams] = useSearchParams()
  const tabInicial = searchParams.get('tab')
  const todoParam = searchParams.get('todo')
  const [tab, setTab] = useState(TABS.includes(tabInicial) ? tabInicial : 'todos')
  const [todos, setTodos] = useState([])
  const [hoje, setHoje] = useState(() => lerCacheDodia(CACHE_TODAY_KEY))
  const [goal, setGoal] = useState(() => lerCacheDodia(CACHE_GOAL_KEY))
  const [detalhesTodo, setDetalhesTodo] = useState(null)
  const [text, setText] = useState('')
  const [priorityNum, setPriorityNum] = useState('')
  const [recurrence, setRecurrence] = useState('NONE')
  const [dueDate, setDueDate] = useState('')
  const [dueTime, setDueTime] = useState('')
  const [sort, setSort] = useState({ key: 'priority', direction: 'asc' })
  const [ocultarAntigos, setOcultarAntigos] = useState(() => {
    try {
      const v = localStorage.getItem('relay.todos.ocultarFechados')
      return v === null ? true : v === '1'
    } catch { return true }
  })
  const [diasFechados, setDiasFechados] = useState(() => {
    try {
      return localStorage.getItem('relay.todos.diasFechados') || '7'
    } catch { return '7' }
  })
  const [error, setError] = useState('')

  const loadHoje = () => getTodayItems()
    .then((d) => {
      setHoje(d)
      gravarCacheDoDia(CACHE_TODAY_KEY, d)
    })
    .catch(() => {})
  const loadGoal = () => getTodayGoal()
    .then((g) => {
      setGoal(g)
      gravarCacheDoDia(CACHE_GOAL_KEY, g)
    })
    .catch(() => {})
  const loadTodos = () => getTodos().then(setTodos).catch((e) => setError(String(e.message || e)))
  const load = () => {
    loadTodos()
    loadHoje()
    loadGoal()
  }

  useEffect(() => {
    load()
    const aoAtualizar = () => load()
    window.addEventListener(TODOS_REFRESH_EVENT, aoAtualizar)
    return () => window.removeEventListener(TODOS_REFRESH_EVENT, aoAtualizar)
  }, [])

  // Atualiza a query preservando os demais parâmetros (ex.: `tab`).
  const setTodoParam = (valor) => {
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev)
      if (valor == null || valor === '') next.delete('todo')
      else next.set('todo', String(valor))
      return next
    }, { replace: true })
  }

  const abrirDetalhes = (td) => {
    if (!td) return
    setDetalhesTodo(td)
    setTodoParam(td.code || td.id)
  }

  const fecharDetalhes = () => {
    setDetalhesTodo(null)
    setTodoParam(null)
  }

  // Deep link `?todo=CODE|ID`: abre o painel quando a lista termina de carregar
  // (ou quando a URL muda externamente). O match evita reabrir após fechar.
  useEffect(() => {
    if (!todoParam || !todos.length) return
    const achado = todos.find(
      (td) => String(td.code ?? '') === todoParam || String(td.id) === todoParam,
    )
    if (!achado) return
    setDetalhesTodo((atual) => (atual && String(atual.id) === String(achado.id) ? atual : achado))
  }, [todoParam, todos])

  useEffect(() => {
    try {
      localStorage.setItem('relay.todos.ocultarFechados', ocultarAntigos ? '1' : '0')
      localStorage.setItem('relay.todos.diasFechados', String(diasFechados))
    } catch { /* sem storage */ }
  }, [ocultarAntigos, diasFechados])

  const onAdd = async () => {
    if (!text.trim()) return
    try {
      const payload = {
        text: text.trim(),
        recurrence,
        dueAt: dueDate ? `${dueDate}T${dueTime || '23:59'}` : null,
      }
      if (priorityNum.trim()) payload.priorityNum = parseInt(priorityNum, 10)
      await addTodo(payload)
      setText('')
      setDueDate('')
      setDueTime('')
      setPriorityNum('')
      setRecurrence('NONE')
      setError('')
      load()
    } catch (e) {
      setError(e.response?.data?.detail || String(e.message || e))
    }
  }

  // Edição inline (prioridade, recorrência, prazo)
  const onEdit = async (id, patch) => {
    try {
      await updateTodo(id, patch)
      load()
    } catch (e) {
      setError(e.response?.data?.detail || String(e.message || e))
    }
  }

  const onToggle = async (todo) => {
    try {
      await updateTodo(todo.id, { done: !todo.done })
      load()
    } catch (e) {
      setError(e.response?.data?.detail || String(e.message || e))
    }
  }

  const onDelete = async (id) => {
    try {
      await deleteTodo(id)
      load()
    } catch (e) {
      setError(e.response?.data?.detail || String(e.message || e))
    }
  }

  const onClearDone = async () => {
    try {
      for (const td of todos.filter((x) => x.done)) await deleteTodo(td.id)
      load()
    } catch (e) {
      setError(e.response?.data?.detail || String(e.message || e))
    }
  }

  const salvarDetalhes = async (texto) => {
    if (!detalhesTodo) return
    await updateTodo(detalhesTodo.id, { details: texto })
    load()
  }

  const dir = sort.direction === 'desc' ? -1 : 1
  const dueTimestamp = (td) => (td.dueAt ? new Date(td.dueAt).getTime() : null)
  const compareDue = (a, b, direction = 1) => {
    const da = dueTimestamp(a)
    const db = dueTimestamp(b)
    if (da === null && db === null) return 0
    if (da === null) return 1
    if (db === null) return -1
    return (da - db) * direction
  }
  const comparePriority = (a, b, direction = 1) => {
    const pa = a.priorityNum ?? 9999
    const pb = b.priorityNum ?? 9999
    return (pa - pb) * direction
  }
  const diasNum = Math.max(1, parseInt(diasFechados, 10) || 7)
  const limiteFechados = Date.now() - diasNum * 24 * 60 * 60 * 1000
  const ehFechadoAntigo = (td) => {
    if (!td.done) return false
    const quando = timestampIso(td.completedAt)
    return quando !== null && quando < limiteFechados
  }
  const ocultos = ocultarAntigos ? todos.filter(ehFechadoAntigo).length : 0
  const visiveis = ocultarAntigos ? todos.filter((td) => !ehFechadoAntigo(td)) : todos
  const sorted = [...visiveis].sort((a, b) => {
    if (a.done !== b.done) return a.done ? 1 : -1
    if (sort.key === 'due') {
      const porData = compareDue(a, b, dir)
      if (porData) return porData
      const porPrioridade = comparePriority(a, b)
      if (porPrioridade) return porPrioridade
    } else {
      const porPrioridade = comparePriority(a, b, dir)
      if (porPrioridade) return porPrioridade
      const porData = compareDue(a, b)
      if (porData) return porData
    }
    if ((a.sortOrder ?? 0) !== (b.sortOrder ?? 0)) return (a.sortOrder ?? 0) - (b.sortOrder ?? 0)
    return a.id - b.id
  })
  const doneCount = todos.filter((x) => x.done).length
  const now = Date.now()

  const recurrenceOptions = RECURRENCES.map(([value, label]) => ({ value, label: t(label) }))

  const columns = [
    {
      key: 'done',
      header: <span className="sr-only">{t('Concluída')}</span>,
      width: 'w-10',
      render: (td) => (
        <Checkbox
          checked={!!td.done}
          onCheckedChange={() => onToggle(td)}
          label={<span className="sr-only">{t('Concluída')}</span>}
        />
      ),
    },
    {
      key: 'code',
      header: <span title={t('Código do TODO (use na API)')}>{t('Código')}</span>,
      width: 'w-28',
      render: (td) => (
        <span
          className="font-mono text-xs text-fg-muted"
          title={t('Código do TODO (use na API)')}
        >
          {td.code || `#${td.id}`}
        </span>
      ),
    },
    {
      key: 'text',
      header: t('Pendência'),
      render: (td) => (
        <div className="min-w-40 max-w-md">
          <span className={td.done ? 'block break-words text-fg-muted line-through' : 'block break-words text-fg'}>
            {td.text}
          </span>
          {td.details && (
            <span
              className="mt-0.5 line-clamp-2 block break-words text-xs text-fg-muted"
              title={td.details}
            >
              {td.details}
            </span>
          )}
        </div>
      ),
    },
    {
      key: 'priority',
      sortable: true,
      header: <span title={t('Prioridade (número) — menor vem primeiro; pode repetir')}>{t('Prior.')}</span>,
      width: 'w-20',
      render: (td) => (
        <PriorityInput
          value={td.priorityNum}
          onCommit={(numero) => onEdit(td.id, { priorityNum: numero })}
        />
      ),
    },
    {
      key: 'recurrence',
      header: t('Recorrência'),
      width: 'w-44',
      render: (td) => (
        <div title={t('Recorrência')}>
          <Select
            size="sm"
            ariaLabel={t('Recorrência')}
            value={td.recurrence || 'NONE'}
            onValueChange={(value) => onEdit(td.id, { recurrence: value })}
            options={recurrenceOptions}
          />
        </div>
      ),
    },
    {
      key: 'due',
      sortable: true,
      header: t('Entrega'),
      width: 'w-72',
      render: (td) => {
        const overdue = !td.done && td.dueAt && new Date(td.dueAt).getTime() <= now
        const tone = dueTone(td.dueAt, td.done)
        const data = toLocalDate(td.dueAt)
        const hora = toLocalTime(td.dueAt)
        const title = overdue ? t('Vencido') : tone === 'danger' ? t('Entrega em até 1 dia') : tone === 'warning' ? t('Entrega em até 4 dias') : tone === 'info' ? t('Entrega em mais de 4 dias') : t('Horário de entrega (opcional)')
        return (
          <div className="flex items-center gap-1.5">
            <Input
              size="sm"
              type="date"
              tone={tone}
              className="w-36"
              title={title}
              aria-label={t('Data de entrega')}
              value={data}
              onChange={(e) => {
                const v = e.target.value
                if (!v) onEdit(td.id, { dueAt: null })
                else onEdit(td.id, { dueAt: `${v}T${hora || '23:59'}` })
              }}
            />
            <Input
              size="sm"
              type="time"
              tone={tone}
              className="w-24"
              title={title}
              aria-label={t('Hora de entrega')}
              value={hora}
              onChange={(e) => {
                const v = e.target.value || '23:59'
                onEdit(td.id, { dueAt: `${data || hojeLocal()}T${v}` })
              }}
            />
          </div>
        )
      },
    },
    {
      key: 'actions',
      header: <span className="sr-only">{t('Ações')}</span>,
      align: 'right',
      width: 'w-72',
      render: (td) => (
        <div className="flex flex-wrap items-center justify-end gap-1">
          <Button
            variant={td.done ? 'secondary' : 'primary'}
            size="sm"
            onClick={() => onToggle(td)}
          >
            {!td.done && <Icon name="check" size={13} />}
            {td.done ? t('Reabrir') : t('Concluir')}
          </Button>
          <Button
            variant="secondary"
            size="sm"
            onClick={() => abrirDetalhes(td)}
            title={t('Detalhes')}
          >
            <Icon name="edit" size={13} />
            {t('Detalhes')}
          </Button>
          {td.dueAt && (
            <Button
              variant="ghost"
              size="sm"
              iconOnly
              aria-label={t('Remover agendamento')}
              title={t('Remover agendamento')}
              onClick={() => onEdit(td.id, { dueAt: null })}
            >
              <Icon name="close" size={14} />
            </Button>
          )}
          <Button
            variant="danger"
            size="sm"
            iconOnly
            aria-label={t('Excluir')}
            title={t('Excluir')}
            onClick={() => onDelete(td.id)}
          >
            <Icon name="close" size={14} />
          </Button>
        </div>
      ),
    },
  ]

  return (
    <div className="space-y-6">
      <PageHeader
        title={t('TODOs')}
        description={t('Lista de pendências e nota do dia em um só lugar.')}
      />

      {hoje ? (() => {
        const r = resumoDoDia(hoje)
        const textoGoal = goal?.objetivo || r.objetivo
        return (
          <div className="space-y-3">
            <Card padding="sm" className="border-accent/30 bg-accent-soft/20">
              <div className="flex items-start gap-3">
                <span className="grid h-control-lg w-control-lg shrink-0 place-items-center rounded-full bg-accent-soft text-accent">
                  <Icon name="target" size={18} />
                </span>
                <div className="min-w-0 flex-1">
                  <p className="text-xs font-semibold uppercase tracking-wide text-fg-muted">{t('Objetivo do dia')}</p>
                  <p className="mt-0.5 break-words text-sm font-medium text-fg">{textoGoal}</p>
                </div>
              </div>
            </Card>
            <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
              <StatCard
                label={t('Fechados hoje')}
                value={r.fechados}
                tone="success"
                icon={<Icon name="check" size={18} />}
                hint={tf('{pct}% do dia concluído', { pct: r.pct })}
              />
              <StatCard
                label={t('Em aberto hoje')}
                value={r.abertos}
                tone="accent"
                icon={<Icon name="calendar" size={18} />}
                hint={t('para concluir hoje')}
              />
              <StatCard
                label={t('Atrasados')}
                value={r.atrasados}
                tone={r.atrasados ? 'warning' : 'neutral'}
                icon={<Icon name="clock" size={18} />}
                hint={t('inclui pendências de dias anteriores')}
              />
              <StatCard
                label={t('Total de hoje')}
                value={r.total}
                tone="neutral"
                icon={<Icon name="clipboard" size={18} />}
                hint={tf('{abertos} aberto(s) · {fechados} feito(s)', { abertos: r.abertos, fechados: r.fechados })}
              />
            </div>
          </div>
        )
      })() : (
        <div className="space-y-3" aria-busy="true">
          <Skeleton h="h-16" />
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            {[0, 1, 2, 3].map((i) => <Skeleton key={i} h="h-24" />)}
          </div>
        </div>
      )}

      <Tabs
        tabs={[
          { value: 'todos', label: t('TODOs') },
          { value: 'hoje', label: t('Para Hoje') },
          { value: 'nota', label: t('Nota do dia') },
        ]}
        value={tab}
        onValueChange={setTab}
        ariaLabel={t('TODOs, Para Hoje e Nota do dia')}
      />

      {tab === 'todos' && (
        <>
      {error && (
        <div role="alert" className="rounded-md border border-danger/30 bg-danger-soft px-3 py-2 text-sm text-danger">
          {error}
        </div>
      )}

      <Toolbar>
        <div className="w-full sm:w-64">
          <Input
            placeholder={t('Nova pendência')}
            aria-label={t('Nova pendência')}
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && onAdd()}
          />
        </div>
        <div className="w-20" title={t('Prioridade (número) — menor vem primeiro; pode repetir')}>
          <Input
            type="number"
            min={1}
            step={1}
            inputMode="numeric"
            placeholder={t('Prior.')}
            aria-label={t('Prioridade (número)')}
            title={t('Prioridade (número) — menor vem primeiro; pode repetir')}
            value={priorityNum}
            onChange={(e) => setPriorityNum(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && onAdd()}
          />
        </div>
        <div className="w-44" title={t('Recorrência')}>
          <Select
            ariaLabel={t('Recorrência')}
            value={recurrence}
            onValueChange={setRecurrence}
            options={recurrenceOptions}
          />
        </div>
        <div className="w-40">
          <Input
            type="date"
            title={t('Data de entrega (opcional)')}
            aria-label={t('Data de entrega')}
            value={dueDate}
            onChange={(e) => setDueDate(e.target.value)}
          />
        </div>
        <div className="w-28">
          <Input
            type="time"
            title={t('Hora de entrega (opcional)')}
            aria-label={t('Hora de entrega')}
            value={dueTime}
            onChange={(e) => {
              const v = e.target.value
              setDueTime(v)
              if (v && !dueDate) setDueDate(hojeLocal())
            }}
          />
        </div>
        <Button onClick={onAdd}>{t('Adicionar')}</Button>
      </Toolbar>

      <DataTable
        dense
        columns={columns}
        rows={sorted}
        rowKey={(td) => td.id}
        rowClassName={(td) => priorityCardClass(td.priorityNum, td.done)}
        sort={sort}
        onSortChange={(next) => setSort(next || { key: 'priority', direction: 'asc' })}
        empty={todos.length > 0 && visiveis.length === 0
          ? t('Todos os TODOs fechados antigos estão ocultos — ajuste o filtro para vê-los.')
          : t('Nenhuma pendência ainda.')}
      />

      <Toolbar
        actions={
          <Button variant="ghost" onClick={onClearDone} disabled={doneCount === 0}>
            {t('Limpar concluídos')}
          </Button>
        }
      >
        <div className="flex flex-wrap items-center gap-2 text-sm text-fg-muted">
          <Checkbox
            checked={ocultarAntigos}
            onCheckedChange={(v) => setOcultarAntigos(!!v)}
            label={t('Ocultar fechados há mais de')}
          />
          <div className="w-16">
            <Input
              size="sm"
              type="number"
              min={1}
              max={365}
              value={diasFechados}
              disabled={!ocultarAntigos}
              onChange={(e) => setDiasFechados(e.target.value)}
              aria-label={t('Ocultar fechados há mais de')}
            />
          </div>
          <span>{t('dias')}</span>
          {ocultos > 0 && <span className="text-xs text-fg-subtle">{tf('{n} oculto(s)', { n: ocultos })}</span>}
          <span className="ml-2 text-sm text-fg-muted">
            {tf('{done} de {total} concluídos', { done: doneCount, total: todos.length })}
          </span>
        </div>
      </Toolbar>
        </>
      )}

      {tab === 'hoje' && <ParaHoje embedded onChange={loadHoje} />}

      {tab === 'nota' && <NotaDoDia />}

      <TodoDetailsDialog
        open={Boolean(detalhesTodo)}
        onOpenChange={(v) => { if (!v) fecharDetalhes() }}
        todo={detalhesTodo}
        onSave={salvarDetalhes}
      />
    </div>
  )
}
