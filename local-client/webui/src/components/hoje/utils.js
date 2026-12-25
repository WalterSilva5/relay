// Utilitários de data, métricas e listas da página Hoje.
// Os TODOs guardam `dueAt` em hora local sem fuso; `completedAt` vem em UTC
// sem fuso (mesmo formato de `_todo_dict` no backend).

export function parseLocal(iso) {
  if (!iso) return null
  const d = new Date(iso)
  return Number.isNaN(d.getTime()) ? null : d
}

export function parseUtc(iso) {
  if (!iso) return null
  const comFuso = /Z$|[+-]\d{2}:?\d{2}$/.test(iso)
  const d = new Date(comFuso ? iso : `${iso}Z`)
  return Number.isNaN(d.getTime()) ? null : d
}

export function startOfLocalDay(d = new Date()) {
  const x = new Date(d)
  x.setHours(0, 0, 0, 0)
  return x
}

export function endOfLocalDay(d = new Date()) {
  const x = new Date(d)
  x.setHours(23, 59, 59, 999)
  return x
}

export function isSameLocalDay(a, b) {
  const da = a instanceof Date ? a : parseLocal(a)
  const db = b instanceof Date ? b : parseLocal(b)
  if (!da || !db) return false
  return (
    da.getFullYear() === db.getFullYear() &&
    da.getMonth() === db.getMonth() &&
    da.getDate() === db.getDate()
  )
}

export function formatLongDate(d = new Date()) {
  try {
    return d.toLocaleDateString('pt-BR', {
      weekday: 'long',
      day: 'numeric',
      month: 'long',
    })
  } catch {
    return ''
  }
}

export function formatTime(iso) {
  const d = parseLocal(iso)
  if (!d) return ''
  return d.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })
}

export function formatDue(iso, now = new Date()) {
  const d = parseLocal(iso)
  if (!d) return ''
  const hora = d.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })
  if (isSameLocalDay(d, now)) return hora
  const dia = d.toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit' })
  return `${dia} ${hora}`
}

export function formatMeetingDate(iso) {
  const d = parseLocal(iso)
  if (!d) return ''
  const dia = d.toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit' })
  const hora = d.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })
  return `${dia} ${hora}`
}

export function formatDuration(seconds) {
  const total = Math.round(Number(seconds) || 0)
  if (!total) return ''
  if (total < 60) return `${total}s`
  const h = Math.floor(total / 3600)
  const m = Math.floor((total % 3600) / 60)
  const s = total % 60
  if (h) return `${h}h ${m}min`
  return s ? `${m}min ${s}s` : `${m}min`
}

export function normalizeText(value) {
  return String(value || '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .trim()
}

// Converte um item do plano "Para Hoje" para o formato de TODO usado nas listas.
function todayItemToTodo(item) {
  if (!item) return null
  const dueAt = item.date && item.time ? `${item.date}T${item.time}:00` : null
  return {
    id: item.id,
    code: item.code || '',
    text: item.text || '',
    done: Boolean(item.done),
    priorityNum: item.priorityNum,
    dueAt,
    completedAt: item.doneAt || null,
  }
}

export function normalizeTodayItem(item) {
  return todayItemToTodo(item)
}

export function computeTodayMetrics(today, todos, todosOk, now) {
  const items = today?.items || []
  const previous = today?.pendingPrevious || []
  const closed = new Set()
  const openToday = new Set()
  const overdue = new Set()
  const start = startOfLocalDay(now)
  const end = endOfLocalDay(now)

  if (todosOk) {
    for (const todo of todos || []) {
      if (todo.done) {
        const quando = todo.completedAt ? parseUtc(todo.completedAt) : null
        if (quando && quando >= start && quando <= end) closed.add(todo.id)
      } else if (todo.dueAt) {
        const due = parseLocal(todo.dueAt)
        if (due && due >= start && due < end) openToday.add(todo.id)
        if (due && due < now) overdue.add(todo.id)
      }
    }
  }

  for (const item of items) {
    if (item.done) {
      closed.add(item.id)
    } else {
      openToday.add(item.id)
      const due = parseLocal(`${item.date || ''}T${item.time || ''}:00`)
      if (due && due < now) overdue.add(item.id)
    }
  }

  if (!todosOk) {
    for (const item of previous) {
      if (item && !item.done) overdue.add(item.id)
    }
  }

  const closedCount = closed.size
  const openCount = openToday.size
  return {
    closed: closedCount,
    open: openCount,
    overdue: overdue.size,
    total: closedCount + openCount,
  }
}

function sortableTime(todo) {
  const due = parseLocal(todo.dueAt)
  return due ? due.getTime() : Number.MAX_SAFE_INTEGER
}

export function buildFocusItems(todos, today, todosOk, now) {
  const end = endOfLocalDay(now).getTime()
  let base
  if (todosOk) {
    base = (todos || []).filter((todo) => {
      if (todo.done) return false
      if (!todo.dueAt) return true
      const due = parseLocal(todo.dueAt)
      return !due || due.getTime() < end
    })
  } else {
    const items = today?.items || []
    const previous = today?.pendingPrevious || []
    base = [...items, ...previous]
      .filter((item) => item && !item.done)
      .map(todayItemToTodo)
      .filter(Boolean)
  }

  return [...base].sort((a, b) => {
    const pa = a.priorityNum ?? 9999
    const pb = b.priorityNum ?? 9999
    if (pa !== pb) return pa - pb
    const ta = sortableTime(a)
    const tb = sortableTime(b)
    if (ta !== tb) return ta - tb
    return (a.id ?? 0) - (b.id ?? 0)
  })
}

export function buildAgendaItems(todos, today, todosOk, now) {
  let base
  if (todosOk) {
    base = (todos || []).filter((todo) => {
      if (!todo.dueAt) return false
      const due = parseLocal(todo.dueAt)
      if (!due) return false
      if (isSameLocalDay(due, now)) return true
      return !todo.done && due < now
    })
  } else {
    const items = today?.items || []
    const previous = today?.pendingPrevious || []
    base = [...items, ...previous]
      .map(todayItemToTodo)
      .filter((todo) => todo && todo.dueAt)
  }

  return [...base].sort((a, b) => sortableTime(a) - sortableTime(b))
}

export function agendaStatus(todo, now) {
  if (todo.done) return 'done'
  const due = parseLocal(todo.dueAt)
  if (!due) return 'later'
  const diff = due.getTime() - now.getTime()
  if (diff < 0) return 'overdue'
  if (diff <= 15 * 60 * 1000) return 'now'
  return 'later'
}

export function isTodoOverdue(todo, now) {
  if (!todo || todo.done || !todo.dueAt) return false
  const due = parseLocal(todo.dueAt)
  return Boolean(due && due < now)
}

export function canSnoozeTodo(todo, now) {
  if (!todo || todo.done || !todo.dueAt) return false
  const due = parseLocal(todo.dueAt)
  if (!due) return false
  return due.getTime() <= endOfLocalDay(now).getTime()
}

export function priorityToneFor(num) {
  const n = Number(num)
  if (!Number.isFinite(n)) return 'neutral'
  if (n <= 1) return 'danger'
  if (n <= 3) return 'warning'
  return 'info'
}

export function flowTasks(board) {
  const columns = [...(board?.columns || [])].sort(
    (a, b) => (a.order ?? 0) - (b.order ?? 0),
  )
  const tasks = []
  columns.forEach((column, index) => {
    if (index === 0 || column.isDone) return
    const nome = normalizeText(column.name)
    if (!nome) return
    if (/\b(backlog|to do|todo|a fazer|fila)\b/.test(nome)) return
    if (/\b(done|concluido|concluida|verified|verificado|accepted|aceito|aceita|feito)\b/.test(nome)) return
    const fluxo = /(doing|dev|review|rework|andamento|progresso|fazendo|execucao|in test|teste|test)/.test(nome)
    if (!fluxo) return
    for (const task of column.tasks || []) {
      if (!task) continue
      tasks.push({ ...task, columnName: column.name })
    }
  })
  return tasks.sort((a, b) => {
    const ta = parseLocal(a.updatedAt)?.getTime() || 0
    const tb = parseLocal(b.updatedAt)?.getTime() || 0
    return tb - ta
  })
}
