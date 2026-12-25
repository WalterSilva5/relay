import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import clsx from 'clsx'
import {
  addTodo,
  apiError,
  dismissReminder,
  getBoard,
  getDayClosing,
  getDueReminders,
  getLiveStatus,
  getPrReviews,
  getProjects,
  getTodayGoal,
  getTodayItems,
  getTodos,
  getWorkspaces,
  listCodeReviewSessions,
  listRecordings,
  snoozeTodo,
  TODOS_CHANGED_EVENT,
  TODOS_REFRESH_EVENT,
  updateTodo,
} from '../api'
import { PROJECT_CHANGED_EVENT, getActiveProjectId } from '../shell/context.js'
import { t, tf } from '../i18n'
import Icon from '../components/Icon.jsx'
import {
  Badge,
  Button,
  Card,
  CardHeader,
  Divider,
  EmptyState,
  Input,
  PageHeader,
  SectionTitle,
  Skeleton,
  StatCard,
  useToast,
} from '../ui'
import {
  agendaStatus,
  buildAgendaItems,
  buildFocusItems,
  canSnoozeTodo,
  computeTodayMetrics,
  flowTasks,
  formatDue,
  formatDuration,
  formatLongDate,
  formatMeetingDate,
  isTodoOverdue,
  priorityToneFor,
} from '../components/hoje/utils.js'

function useNow(intervalMs = 30000) {
  const [now, setNow] = useState(() => new Date())
  useEffect(() => {
    const tick = () => setNow(new Date())
    const id = setInterval(tick, intervalMs)
    window.addEventListener('focus', tick)
    return () => {
      clearInterval(id)
      window.removeEventListener('focus', tick)
    }
  }, [intervalMs])
  return now
}

function useTodayData() {
  const [state, setState] = useState({
    loading: true,
    goal: null,
    goalError: '',
    today: null,
    todayError: '',
    todos: [],
    todosOk: false,
    todosError: '',
  })

  const load = useCallback(async ({ quiet = false } = {}) => {
    if (!quiet) setState((prev) => ({ ...prev, loading: true }))
    const [goalRes, todayRes, todosRes] = await Promise.allSettled([
      getTodayGoal(),
      getTodayItems(),
      getTodos(),
    ])
    setState((prev) => ({
      loading: false,
      goal: goalRes.status === 'fulfilled' ? goalRes.value : prev.goal,
      goalError: goalRes.status === 'rejected' ? apiError(goalRes.reason) : '',
      today: todayRes.status === 'fulfilled' ? todayRes.value : prev.today,
      todayError: todayRes.status === 'rejected' ? apiError(todayRes.reason) : '',
      todos:
        todosRes.status === 'fulfilled' && Array.isArray(todosRes.value)
          ? todosRes.value
          : prev.todos,
      todosOk: todosRes.status === 'fulfilled' ? true : prev.todosOk,
      todosError: todosRes.status === 'rejected' ? apiError(todosRes.reason) : '',
    }))
  }, [])

  const reload = useCallback(() => load({ quiet: true }), [load])

  useEffect(() => {
    let timer = null
    const agendar = () => {
      if (timer) clearTimeout(timer)
      timer = setTimeout(() => {
        load({ quiet: true })
      }, 250)
    }

    load()
    window.addEventListener(TODOS_CHANGED_EVENT, agendar)
    window.addEventListener(TODOS_REFRESH_EVENT, agendar)
    window.addEventListener('focus', agendar)
    const poll = setInterval(() => load({ quiet: true }), 60000)

    return () => {
      if (timer) clearTimeout(timer)
      clearInterval(poll)
      window.removeEventListener(TODOS_CHANGED_EVENT, agendar)
      window.removeEventListener(TODOS_REFRESH_EVENT, agendar)
      window.removeEventListener('focus', agendar)
    }
  }, [load])

  return { ...state, reload }
}

function useDayClosing() {
  const [state, setState] = useState({ data: null, loading: true })
  useEffect(() => {
    let vivo = true
    const load = () => {
      getDayClosing()
        .then((d) => {
          if (vivo) setState({ data: d || null, loading: false })
        })
        .catch(() => {
          if (vivo) setState({ data: null, loading: false })
        })
    }
    load()
    const id = setInterval(load, 60000)
    window.addEventListener('focus', load)
    return () => {
      vivo = false
      clearInterval(id)
      window.removeEventListener('focus', load)
    }
  }, [])
  return state
}

function useActiveProject() {
  const [state, setState] = useState({
    loading: true,
    workspace: null,
    workspaceId: '',
    projectId: null,
    project: null,
    error: '',
  })

  const load = useCallback(async () => {
    try {
      const [ws, projetos] = await Promise.all([getWorkspaces(), getProjects()])
      const lista = Array.isArray(projetos) ? projetos : []
      const activeWsId = ws?.active || ''
      const workspace = (ws?.workspaces || []).find((w) => w.id === activeWsId) || null
      const pid = getActiveProjectId(activeWsId)
      const project =
        pid !== null && pid !== undefined
          ? lista.find((p) => String(p.id) === String(pid)) || null
          : null
      setState({
        loading: false,
        workspace,
        workspaceId: activeWsId,
        projectId: project ? project.id : null,
        project,
        error: '',
      })
    } catch (e) {
      setState((prev) => ({ ...prev, loading: false, error: apiError(e) }))
    }
  }, [])

  useEffect(() => {
    load()
    const onChange = () => load()
    window.addEventListener(PROJECT_CHANGED_EVENT, onChange)
    window.addEventListener('focus', onChange)
    return () => {
      window.removeEventListener(PROJECT_CHANGED_EVENT, onChange)
      window.removeEventListener('focus', onChange)
    }
  }, [load])

  return state
}

const EMPTY_PROJECT_DATA = {
  loading: false,
  prReviews: [],
  sessions: [],
  board: null,
  prError: '',
  sessionsError: '',
  boardError: '',
}

function useProjectData(projectId) {
  const [state, setState] = useState(EMPTY_PROJECT_DATA)
  const [tick, setTick] = useState(0)
  const reload = useCallback(() => setTick((v) => v + 1), [])

  useEffect(() => {
    if (!projectId) {
      setState(EMPTY_PROJECT_DATA)
      return undefined
    }
    let vivo = true
    setState({ ...EMPTY_PROJECT_DATA, loading: true })
    Promise.allSettled([
      getPrReviews(projectId),
      listCodeReviewSessions(projectId),
      getBoard(projectId),
    ]).then(([prRes, crRes, boardRes]) => {
      if (!vivo) return
      setState({
        loading: false,
        prReviews:
          prRes.status === 'fulfilled' && Array.isArray(prRes.value) ? prRes.value : [],
        sessions:
          crRes.status === 'fulfilled' && Array.isArray(crRes.value) ? crRes.value : [],
        board: boardRes.status === 'fulfilled' ? boardRes.value || null : null,
        prError: prRes.status === 'rejected' ? apiError(prRes.reason) : '',
        sessionsError: crRes.status === 'rejected' ? apiError(crRes.reason) : '',
        boardError: boardRes.status === 'rejected' ? apiError(boardRes.reason) : '',
      })
    })
    return () => {
      vivo = false
    }
  }, [projectId, tick])

  return { ...state, reload }
}

function LoadingRows({ count = 3 }) {
  return (
    <div className="space-y-2" aria-hidden="true">
      {Array.from({ length: count }).map((_, index) => (
        <div key={index} className="flex items-center gap-2">
          <Skeleton w="w-4" h="h-4" rounded="rounded-sm" />
          <Skeleton w="w-full" h="h-4" />
        </div>
      ))}
    </div>
  )
}

function CheckButton({ checked, busy, label, onToggle }) {
  return (
    <button
      type="button"
      role="checkbox"
      aria-checked={checked}
      aria-label={label}
      title={label}
      disabled={busy}
      onClick={onToggle}
      className={clsx(
        'mt-0.5 inline-flex size-4 shrink-0 items-center justify-center rounded-sm border shadow-xs transition-colors',
        'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/25',
        'disabled:cursor-not-allowed disabled:opacity-50',
        checked
          ? 'border-accent bg-accent text-accent-contrast'
          : 'border-border-strong bg-surface hover:border-accent',
      )}
    >
      {checked ? <Icon name="check" size={12} /> : null}
    </button>
  )
}

function FocusCard({ data, now }) {
  const [texto, setTexto] = useState('')
  const [saving, setSaving] = useState(false)
  const [captureError, setCaptureError] = useState('')
  const [busyId, setBusyId] = useState(null)
  const toast = useToast()

  const focusItems = useMemo(
    () => buildFocusItems(data.todos, data.today, data.todosOk, now),
    [data.todos, data.today, data.todosOk, now],
  )
  const visible = focusItems.slice(0, 6)
  const loadError = data.todosError || data.todayError

  const adicionar = async (event) => {
    event?.preventDefault?.()
    const valor = texto.trim()
    if (!valor || saving) return
    setSaving(true)
    setCaptureError('')
    try {
      await addTodo({ text: valor })
      setTexto('')
      toast({ title: t('TODO adicionado.'), tone: 'success' })
      await data.reload()
    } catch (e) {
      const msg = apiError(e)
      setCaptureError(msg)
      toast({ title: msg, tone: 'danger' })
    } finally {
      setSaving(false)
    }
  }

  const alternar = async (todo) => {
    if (busyId === todo.id) return
    setBusyId(todo.id)
    try {
      await updateTodo(todo.id, { done: !todo.done })
      toast({
        title: todo.done ? t('TODO reaberto.') : t('TODO concluído.'),
        tone: 'success',
      })
      await data.reload()
    } catch (e) {
      toast({ title: apiError(e), tone: 'danger' })
    } finally {
      setBusyId(null)
    }
  }

  const adiar = async (todo) => {
    if (busyId === todo.id) return
    setBusyId(todo.id)
    try {
      await snoozeTodo(todo.id, 10)
      toast({ title: t('TODO adiado por 10 minutos.'), tone: 'success' })
      await data.reload()
    } catch (e) {
      toast({ title: apiError(e), tone: 'danger' })
    } finally {
      setBusyId(null)
    }
  }

  return (
    <Card>
      <CardHeader
        title={t('Foco agora')}
        description={t('Prioridades abertas de hoje e atrasadas')}
        action={
          <Badge variant="neutral" size="sm">
            {tf('{n} abertos', { n: focusItems.length })}
          </Badge>
        }
      />

      <form onSubmit={adicionar} className="mt-3 flex flex-col gap-2 sm:flex-row">
        <label htmlFor="hoje-quick-add" className="sr-only">
          {t('Nova prioridade')}
        </label>
        <Input
          id="hoje-quick-add"
          value={texto}
          onChange={(e) => setTexto(e.target.value)}
          placeholder={t('Adicionar prioridade rápida e pressionar Enter…')}
          aria-label={t('Nova prioridade')}
          disabled={saving}
          className="min-w-0 flex-1"
        />
        <Button
          type="submit"
          size="md"
          loading={saving}
          disabled={saving || !texto.trim()}
          className="shrink-0"
        >
          <Icon name="plus" size={14} />
          {t('Adicionar')}
        </Button>
      </form>

      {captureError ? (
        <p
          role="alert"
          className="mt-2 rounded-md border border-danger/30 bg-danger-soft px-3 py-2 text-xs text-danger"
        >
          {captureError}
        </p>
      ) : null}

      <div className="mt-3">
        {data.loading ? (
          <LoadingRows count={4} />
        ) : (
          <>
            {loadError ? (
              <div
                role="alert"
                className="mb-2 flex flex-wrap items-center justify-between gap-2 rounded-md border border-danger/30 bg-danger-soft px-3 py-2 text-xs text-danger"
              >
                <span>{tf('Não foi possível carregar os TODOs: {erro}', { erro: loadError })}</span>
                <Button variant="ghost" size="sm" onClick={() => data.reload()}>
                  {t('Tentar novamente')}
                </Button>
              </div>
            ) : null}

            {visible.length === 0 ? (
              <EmptyState
                icon={<Icon name="check" size={18} />}
                title={t('Nada em aberto por aqui')}
                description={t('Adicione uma prioridade acima ou monte o plano do dia em Para Hoje.')}
              />
            ) : (
              <ul className="divide-y divide-border">
                {visible.map((todo) => {
                  const overdue = isTodoOverdue(todo, now)
                  const snooze = canSnoozeTodo(todo, now)
                  const busy = busyId === todo.id
                  const ref = todo.code || todo.id
                  return (
                    <li
                      key={todo.id}
                      className="flex flex-col gap-2 py-2.5 first:pt-0 last:pb-0 sm:flex-row sm:items-center sm:justify-between"
                    >
                      <div className="flex min-w-0 flex-1 items-start gap-2.5">
                        <CheckButton
                          checked={Boolean(todo.done)}
                          busy={busy}
                          label={
                            todo.done
                              ? tf('Reabrir {ref}', { ref: todo.code || todo.text })
                              : tf('Concluir {ref}', { ref: todo.code || todo.text })
                          }
                          onToggle={() => alternar(todo)}
                        />
                        <div className="min-w-0 flex-1">
                          <div className="flex flex-wrap items-center gap-1.5">
                            {todo.code ? (
                              <span className="font-mono text-xs text-fg-subtle">{todo.code}</span>
                            ) : null}
                            {todo.priorityNum !== null && todo.priorityNum !== undefined ? (
                              <Badge variant={priorityToneFor(todo.priorityNum)} size="sm">
                                #{todo.priorityNum}
                              </Badge>
                            ) : null}
                            {overdue ? (
                              <Badge variant="danger" size="sm">
                                {t('atrasado')}
                              </Badge>
                            ) : null}
                            {todo.dueAt ? (
                              <span className="font-mono text-xs tabular-nums text-fg-muted">
                                {formatDue(todo.dueAt, now)}
                              </span>
                            ) : null}
                          </div>
                          <p
                            className={clsx(
                              'mt-1 truncate text-sm',
                              todo.done ? 'text-fg-muted line-through' : 'text-fg',
                            )}
                            title={todo.text}
                          >
                            {todo.text}
                          </p>
                        </div>
                      </div>

                      <div className="flex shrink-0 flex-wrap items-center gap-1.5 pl-6 sm:flex-nowrap sm:pl-0">
                        {snooze ? (
                          <Button
                            variant="ghost"
                            size="sm"
                            loading={busy}
                            disabled={busy}
                            onClick={() => adiar(todo)}
                          >
                            {t('Adiar 10min')}
                          </Button>
                        ) : null}
                        <Button
                          as={Link}
                          to={`/todos?todo=${encodeURIComponent(ref)}`}
                          variant="ghost"
                          size="sm"
                          title={t('Detalhes')}
                        >
                          {t('Detalhes')}
                        </Button>
                      </div>
                    </li>
                  )
                })}
              </ul>
            )}

            {focusItems.length > visible.length ? (
              <p className="mt-2 text-xs text-fg-muted">
                {tf('Mostrando {shown} de {total} prioridades abertas.', {
                  shown: visible.length,
                  total: focusItems.length,
                })}
              </p>
            ) : null}
          </>
        )}
      </div>

      <Divider className="my-3" />
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Button as={Link} to="/todos" variant="link" size="sm">
          {t('Ver todos os TODOs')}
        </Button>
        <Button as={Link} to="/todos?tab=hoje" variant="link" size="sm">
          {t('Para Hoje')}
        </Button>
      </div>
    </Card>
  )
}

function AgendaCard({ data, now }) {
  const toast = useToast()
  const [busyId, setBusyId] = useState(null)
  const [reminders, setReminders] = useState({ loading: true, items: [], todos: null })
  const [dismissing, setDismissing] = useState(null)

  const agenda = useMemo(
    () => buildAgendaItems(data.todos, data.today, data.todosOk, now),
    [data.todos, data.today, data.todosOk, now],
  )
  const visible = agenda.slice(0, 8)

  const loadReminders = useCallback(async () => {
    try {
      const d = await getDueReminders()
      setReminders({
        loading: false,
        items: Array.isArray(d?.items) ? d.items : [],
        todos: d?.todos || null,
      })
    } catch {
      setReminders((prev) => ({ ...prev, loading: false }))
    }
  }, [])

  useEffect(() => {
    loadReminders()
    const id = setInterval(loadReminders, 30000)
    window.addEventListener('focus', loadReminders)
    return () => {
      clearInterval(id)
      window.removeEventListener('focus', loadReminders)
    }
  }, [loadReminders])

  const reabrir = async (todo) => {
    if (busyId === todo.id) return
    setBusyId(todo.id)
    try {
      await updateTodo(todo.id, { done: false })
      toast({ title: t('TODO reaberto.'), tone: 'success' })
      await data.reload()
    } catch (e) {
      toast({ title: apiError(e), tone: 'danger' })
    } finally {
      setBusyId(null)
    }
  }

  const dispensar = async (id) => {
    if (dismissing) return
    setDismissing(id)
    const anteriores = reminders.items
    setReminders((prev) => ({ ...prev, items: prev.items.filter((item) => item.id !== id) }))
    try {
      await dismissReminder(id)
      toast({ title: t('Lembrete dispensado.'), tone: 'success' })
    } catch (e) {
      setReminders((prev) => ({ ...prev, items: anteriores }))
      toast({ title: apiError(e), tone: 'danger' })
    } finally {
      setDismissing(null)
    }
  }

  const statusMeta = (status) => {
    if (status === 'done') {
      return { variant: 'success', dot: 'bg-success', label: t('feito') }
    }
    if (status === 'overdue') {
      return { variant: 'danger', dot: 'bg-danger', label: t('atrasado') }
    }
    if (status === 'now') {
      return { variant: 'warning', dot: 'bg-warning', label: t('agora') }
    }
    return { variant: 'neutral', dot: 'bg-info', label: t('mais tarde') }
  }

  const remindersTodos = reminders.todos || {}
  const nextTodo =
    (remindersTodos.items && remindersTodos.items[0]) ||
    (remindersTodos.overdueItems && remindersTodos.overdueItems[0]) ||
    null

  return (
    <Card>
      <CardHeader title={t('Agenda do dia')} description={t('Compromissos e prazos de hoje')} />

      <div className="mt-3">
        {data.loading ? (
          <LoadingRows count={3} />
        ) : visible.length === 0 ? (
          <div className="flex items-center gap-2 rounded-md border border-dashed border-border px-3 py-4 text-sm text-fg-muted">
            <Icon name="calendar" size={16} className="shrink-0" />
            <span>{t('Nada agendado para hoje.')}</span>
          </div>
        ) : (
          <ul className="divide-y divide-border">
            {visible.map((todo) => {
              const status = agendaStatus(todo, now)
              const info = statusMeta(status)
              const busy = busyId === todo.id
              return (
                <li
                  key={todo.id}
                  className="flex flex-col gap-1 py-2 first:pt-0 last:pb-0 sm:flex-row sm:items-center sm:justify-between sm:gap-3"
                >
                  <div className="flex min-w-0 flex-1 items-center gap-2.5">
                    <span className="shrink-0 font-mono text-xs tabular-nums text-fg-muted">
                      {formatDue(todo.dueAt, now)}
                    </span>
                    <span
                      aria-hidden="true"
                      className={clsx('size-2 shrink-0 rounded-full', info.dot)}
                    />
                    <span
                      className={clsx(
                        'min-w-0 truncate text-sm',
                        todo.done ? 'text-fg-muted line-through' : 'text-fg',
                      )}
                      title={todo.text}
                    >
                      {todo.code ? (
                        <span className="mr-1.5 font-mono text-xs text-fg-subtle">{todo.code}</span>
                      ) : null}
                      {todo.text}
                    </span>
                  </div>
                  <div className="flex shrink-0 items-center gap-1.5 pl-7 sm:pl-0">
                    <Badge variant={info.variant} size="sm">
                      {info.label}
                    </Badge>
                    {todo.done ? (
                      <Button
                        variant="ghost"
                        size="sm"
                        loading={busy}
                        disabled={busy}
                        onClick={() => reabrir(todo)}
                      >
                        {t('Reabrir')}
                      </Button>
                    ) : null}
                  </div>
                </li>
              )
            })}
          </ul>
        )}

        {agenda.length > visible.length ? (
          <p className="mt-2 text-xs text-fg-muted">
            {tf('Mais {n} itens com horário no dia.', { n: agenda.length - visible.length })}
          </p>
        ) : null}
      </div>

      <Divider className="my-3" />

      <div>
        <SectionTitle>{t('Lembretes ativos')}</SectionTitle>
        <div className="mt-2 space-y-2">
          {reminders.loading ? (
            <Skeleton w="w-full" h="h-10" />
          ) : (reminders.items || []).length === 0 ? (
            <p className="text-xs text-fg-subtle">{t('Nenhum lembrete ativo agora.')}</p>
          ) : (
            reminders.items.map((item) => (
              <div
                key={item.id}
                className="rounded-md border border-info/30 bg-info-soft/40 p-3"
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Badge variant="info" size="sm">
                        {item.time}
                      </Badge>
                      <span className="text-sm font-medium text-fg">{item.title}</span>
                    </div>
                    {item.message ? (
                      <p className="mt-1 text-xs text-fg-muted">{item.message}</p>
                    ) : null}
                    <p className="mt-1.5 text-xs text-fg-muted">
                      {tf('{open} TODO(s) aberto(s) · {overdue} vencido(s) · {done} feito(s)', {
                        open: remindersTodos.open ?? 0,
                        overdue: remindersTodos.overdue ?? 0,
                        done: remindersTodos.done ?? 0,
                      })}
                    </p>
                    {nextTodo ? (
                      <p className="mt-0.5 truncate text-xs text-fg-subtle" title={nextTodo.text}>
                        {tf('Próximo: {item}', {
                          item: `${nextTodo.code ? `${nextTodo.code} · ` : ''}${nextTodo.text || ''}`,
                        })}
                      </p>
                    ) : null}
                  </div>
                  <Button
                    variant="secondary"
                    size="sm"
                    loading={dismissing === item.id}
                    disabled={Boolean(dismissing)}
                    onClick={() => dispensar(item.id)}
                  >
                    {t('Dispensar')}
                  </Button>
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </Card>
  )
}

function MeetingsCard() {
  const [state, setState] = useState({ loading: true, live: null, items: [] })

  const load = useCallback(async () => {
    const [liveRes, recRes] = await Promise.allSettled([
      getLiveStatus(),
      listRecordings({ limit: 5 }),
    ])
    setState((prev) => ({
      loading: false,
      live: liveRes.status === 'fulfilled' ? liveRes.value : prev.live,
      items:
        recRes.status === 'fulfilled' && Array.isArray(recRes.value)
          ? recRes.value
          : prev.items,
    }))
  }, [])

  useEffect(() => {
    load()
    const id = setInterval(load, 30000)
    const onRecording = () => load()
    window.addEventListener('focus', load)
    window.addEventListener('relay:recording-changed', onRecording)
    return () => {
      clearInterval(id)
      window.removeEventListener('focus', load)
      window.removeEventListener('relay:recording-changed', onRecording)
    }
  }, [load])

  const gravando = Boolean(state.live?.recording)

  return (
    <Card>
      <CardHeader
        title={t('Reuniões')}
        action={
          <Button as={Link} to="/reunioes" variant="secondary" size="sm">
            <Icon name="mic" size={14} />
            {t('Gravar reunião')}
          </Button>
        }
      />

      {gravando ? (
        <Link
          to="/reunioes"
          className="mt-3 flex items-center justify-between gap-2 rounded-md border border-danger/30 bg-danger-soft/50 px-3 py-2 transition-colors hover:bg-danger-soft focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/25"
        >
          <span className="flex min-w-0 items-center gap-2 text-sm font-medium text-danger">
            <span aria-hidden="true" className="size-2 shrink-0 animate-pulse rounded-full bg-danger" />
            <span className="truncate">
              {t('Gravando agora')}
              {state.live?.title ? ` · ${state.live.title}` : ''}
            </span>
          </span>
          <span className="shrink-0 text-xs font-medium text-danger">{t('Abrir')}</span>
        </Link>
      ) : null}

      <div className="mt-3">
        {state.loading ? (
          <LoadingRows count={3} />
        ) : state.items.length === 0 ? (
          <EmptyState
            icon={<Icon name="mic" size={18} />}
            title={t('Nenhuma gravação recente')}
          />
        ) : (
          <ul className="divide-y divide-border">
            {state.items.slice(0, 5).map((recording) => {
              const duracao = formatDuration(recording.duration)
              return (
                <li key={recording.id}>
                  <Link
                    to="/reunioes"
                    className="flex items-start justify-between gap-2 rounded-md px-1 py-2 transition-colors hover:bg-surface-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/25"
                  >
                    <div className="min-w-0">
                      <p
                        className="truncate text-sm text-fg"
                        title={recording.title || t('(sem título)')}
                      >
                        {recording.title || t('(sem título)')}
                      </p>
                      <p className="mt-0.5 text-xs text-fg-muted">
                        {formatMeetingDate(recording.createdAt)}
                        {duracao ? ` · ${duracao}` : ''}
                      </p>
                    </div>
                    <Icon name="mic" size={14} className="mt-1 shrink-0 text-fg-subtle" />
                  </Link>
                </li>
              )
            })}
          </ul>
        )}
      </div>

      {!state.loading && state.items.length > 0 ? (
        <>
          <Divider className="my-3" />
          <Button as={Link} to="/reunioes" variant="link" size="sm">
            {t('Ver todas as reuniões')}
          </Button>
        </>
      ) : null}
    </Card>
  )
}

function CodeCard({ projectCtx, projectData }) {
  const project = projectCtx.project

  if (projectCtx.loading) {
    return (
      <Card>
        <CardHeader title={t('Código e revisões')} />
        <div className="mt-3">
          <LoadingRows count={3} />
        </div>
      </Card>
    )
  }

  if (!projectCtx.projectId) {
    return (
      <Card>
        <CardHeader title={t('Código e revisões')} />
        <p className="mt-3 flex items-start gap-2 text-sm text-fg-muted">
          <Icon name="folder" size={16} className="mt-0.5 shrink-0" />
          <span>{t('Selecione um projeto na barra superior para ver revisões e cards.')}</span>
        </p>
      </Card>
    )
  }

  if (projectData.loading) {
    return (
      <Card>
        <CardHeader title={t('Código e revisões')} description={project?.name} />
        <div className="mt-3">
          <LoadingRows count={3} />
        </div>
      </Card>
    )
  }

  const prReviews = projectData.prReviews || []
  const sessions = projectData.sessions || []
  const draftCount = prReviews.filter((review) => review.status !== 'SENT').length
  const prLabel =
    draftCount === 1
      ? t('1 PR review em rascunho')
      : tf('{n} PR reviews em rascunho', { n: draftCount })
  const sessionLabel =
    sessions.length === 1
      ? t('1 sessão de code review')
      : tf('{n} sessões de code review', { n: sessions.length })

  return (
    <Card>
      <CardHeader
        title={t('Código e revisões')}
        description={project?.name}
        action={
          <Button as={Link} to="/reviews" variant="link" size="sm">
            {t('Abrir')}
          </Button>
        }
      />

      <div className="mt-3 space-y-3">
        <div className="rounded-md border border-border bg-surface-2 p-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-sm font-medium text-fg">{prLabel}</p>
            <Button as={Link} to="/reviews?tab=pr" variant="link" size="sm">
              {t('Ver PRs')}
            </Button>
          </div>
          {projectData.prError ? (
            <p role="alert" className="mt-1.5 text-xs text-danger">
              {tf('Não foi possível carregar PR reviews: {erro}', { erro: projectData.prError })}
            </p>
          ) : prReviews.length === 0 ? (
            <p className="mt-1.5 text-xs text-fg-subtle">{t('Nenhum PR review ainda.')}</p>
          ) : (
            <ul className="mt-2 space-y-1">
              {prReviews.slice(0, 3).map((review) => (
                <li key={review.id} className="min-w-0">
                  <Link
                    to="/reviews?tab=pr"
                    className="block truncate text-xs text-fg-muted hover:text-fg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/25"
                    title={review.prTitle || review.repo || ''}
                  >
                    <span className="font-mono text-fg-subtle">
                      #{review.prNumber ?? review.id}
                    </span>{' '}
                    {review.prTitle || review.repo || t('(sem título)')}
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="rounded-md border border-border bg-surface-2 p-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-sm font-medium text-fg">{sessionLabel}</p>
            <Button as={Link} to="/reviews?tab=code" variant="link" size="sm">
              {t('Ver code review')}
            </Button>
          </div>
          {projectData.sessionsError ? (
            <p role="alert" className="mt-1.5 text-xs text-danger">
              {tf('Não foi possível carregar code review: {erro}', {
                erro: projectData.sessionsError,
              })}
            </p>
          ) : sessions.length === 0 ? (
            <p className="mt-1.5 text-xs text-fg-subtle">{t('Nenhuma sessão de code review ainda.')}</p>
          ) : (
            <ul className="mt-2 space-y-1">
              {sessions.slice(0, 3).map((session) => (
                <li key={session.id} className="min-w-0">
                  <Link
                    to="/reviews?tab=code"
                    className="block truncate font-mono text-xs text-fg-muted hover:text-fg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/25"
                    title={`${session.baseRef || '?'} → ${session.headRef || t('worktree')}`}
                  >
                    {session.baseRef || '?'} → {session.headRef || t('worktree')}
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </div>

        {projectData.prError || projectData.sessionsError ? (
          <Button variant="ghost" size="sm" onClick={() => projectData.reload()}>
            {t('Tentar novamente')}
          </Button>
        ) : null}
      </div>
    </Card>
  )
}

function BoardCard({ projectCtx, projectData }) {
  const project = projectCtx.project

  if (projectCtx.loading) {
    return (
      <Card>
        <CardHeader title={t('Cards em andamento')} />
        <div className="mt-3">
          <LoadingRows count={3} />
        </div>
      </Card>
    )
  }

  if (!projectCtx.projectId) {
    return (
      <Card>
        <CardHeader title={t('Cards em andamento')} />
        <p className="mt-3 text-sm text-fg-muted">
          {t('Selecione um projeto na barra superior para ver cards em andamento.')}
        </p>
      </Card>
    )
  }

  if (projectData.loading) {
    return (
      <Card>
        <CardHeader title={t('Cards em andamento')} description={project?.name} />
        <div className="mt-3">
          <LoadingRows count={3} />
        </div>
      </Card>
    )
  }

  const tasks = flowTasks(projectData.board)
  const visible = tasks.slice(0, 5)

  return (
    <Card>
      <CardHeader
        title={t('Cards em andamento')}
        description={project?.name}
        action={
          <Button as={Link} to={`/board/${projectCtx.projectId}`} variant="link" size="sm">
            {t('Abrir board')}
          </Button>
        }
      />

      <div className="mt-3">
        {projectData.boardError ? (
          <div
            role="alert"
            className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-danger/30 bg-danger-soft px-3 py-2 text-xs text-danger"
          >
            <span>
              {tf('Não foi possível carregar o board: {erro}', { erro: projectData.boardError })}
            </span>
            <Button variant="ghost" size="sm" onClick={() => projectData.reload()}>
              {t('Tentar novamente')}
            </Button>
          </div>
        ) : visible.length === 0 ? (
          <div className="flex items-center gap-2 rounded-md border border-dashed border-border px-3 py-4 text-sm text-fg-muted">
            <Icon name="board" size={16} className="shrink-0" />
            <span>{t('Nenhuma tarefa em andamento nas colunas de fluxo.')}</span>
          </div>
        ) : (
          <>
            <ul className="space-y-2">
              {visible.map((task) => (
                <li key={task.id}>
                  <Link
                    to={`/board/${projectCtx.projectId}?task=${encodeURIComponent(task.code || task.id)}`}
                    className="block rounded-md border border-border bg-surface-2 px-3 py-2 transition-colors hover:bg-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/25"
                  >
                    <div className="flex flex-wrap items-center gap-1.5">
                      {task.code ? (
                        <span className="font-mono text-xs text-fg-subtle">{task.code}</span>
                      ) : null}
                      <Badge variant="info" size="sm">
                        {task.columnName}
                      </Badge>
                    </div>
                    <p className="mt-1 truncate text-sm text-fg" title={task.title}>
                      {task.title}
                    </p>
                    {task.assignee ? (
                      <p className="mt-1 flex items-center gap-1 truncate text-xs text-fg-muted">
                        <Icon name="users" size={12} className="shrink-0" />
                        <span className="truncate">{task.assignee}</span>
                      </p>
                    ) : null}
                  </Link>
                </li>
              ))}
            </ul>
            {tasks.length > visible.length ? (
              <p className="mt-2 text-xs text-fg-muted">
                {tf('Mostrando {shown} de {total} cards em fluxo.', {
                  shown: visible.length,
                  total: tasks.length,
                })}
              </p>
            ) : null}
          </>
        )}
      </div>
    </Card>
  )
}

function ContextCard({ projectCtx }) {
  const { workspace, project, projectId, loading, error } = projectCtx

  const links = [
    { to: projectId ? `/board/${projectId}` : '/board', label: t('Board'), icon: 'board' },
    { to: '/todos', label: t('TODOs'), icon: 'check' },
    { to: '/todos?tab=hoje', label: t('Para Hoje'), icon: 'sun' },
    { to: '/calendario', label: t('Calendário'), icon: 'calendar' },
    { to: '/reunioes', label: t('Reuniões'), icon: 'mic' },
    { to: '/dashboard', label: t('Visão geral'), icon: 'dashboard' },
  ]

  return (
    <Card>
      <CardHeader title={t('Contexto')} />

      {error ? (
        <p
          role="alert"
          className="mt-3 rounded-md border border-danger/30 bg-danger-soft px-3 py-2 text-xs text-danger"
        >
          {error}
        </p>
      ) : null}

      <div className="mt-3 space-y-2">
        {loading ? (
          <>
            <Skeleton w="w-full" h="h-12" />
            <Skeleton w="w-full" h="h-12" />
          </>
        ) : (
          <>
            <div className="rounded-md border border-border bg-surface-2 px-3 py-2">
              <p className="text-xs font-medium uppercase tracking-wide text-fg-muted">
                {t('Workspace')}
              </p>
              <p className="mt-1 flex items-center gap-1.5 text-sm font-medium text-fg">
                <span aria-hidden="true" className="shrink-0">
                  {workspace?.icon || '📁'}
                </span>
                <span className="truncate">{workspace?.name || workspace?.id || '—'}</span>
              </p>
            </div>

            <div className="rounded-md border border-border bg-surface-2 px-3 py-2">
              <p className="text-xs font-medium uppercase tracking-wide text-fg-muted">
                {t('Projeto ativo')}
              </p>
              {project ? (
                <p className="mt-1 flex min-w-0 items-center gap-1.5">
                  {project.key ? (
                    <Badge variant="accent" size="sm">
                      {project.key}
                    </Badge>
                  ) : null}
                  <span className="truncate text-sm font-medium text-fg">{project.name}</span>
                </p>
              ) : (
                <p className="mt-1 text-sm text-fg-muted">{t('Nenhum projeto selecionado')}</p>
              )}
            </div>
          </>
        )}
      </div>

      <Divider className="my-3" />
      <SectionTitle>{t('Atalhos')}</SectionTitle>
      <div className="mt-2 flex flex-wrap gap-1.5">
        {links.map((link) => (
          <Button
            key={link.to}
            as={Link}
            to={link.to}
            variant="secondary"
            size="sm"
          >
            <Icon name={link.icon} size={13} />
            {link.label}
          </Button>
        ))}
      </div>
    </Card>
  )
}

function DayClosingBanner({ now, dayClosing }) {
  const data = dayClosing?.data
  if (!data || data.closed) return null
  const startHour = Number(data.startHour ?? 18)
  if (now.getHours() < startHour) return null

  return (
    <div
      role="status"
      className="flex flex-col gap-3 rounded-lg border border-warning/40 bg-warning-soft/50 p-3 shadow-xs sm:flex-row sm:items-center sm:justify-between"
    >
      <div className="flex min-w-0 items-start gap-2.5">
        <Icon name="moon" size={18} className="mt-0.5 shrink-0 text-warning" />
        <div className="min-w-0">
          <p className="text-sm font-medium text-fg">{t('Hora de encerrar o dia')}</p>
          <p className="mt-0.5 text-xs text-fg-muted">
            {tf('Já passou das {hora}h. Encerre o dia para pausar os lembretes até amanhã.', {
              hora: startHour,
            })}
          </p>
        </div>
      </div>
      <Button
        variant="secondary"
        size="sm"
        className="shrink-0 self-start sm:self-auto"
        onClick={() => window.dispatchEvent(new CustomEvent('relay:open-day-closing'))}
      >
        {t('Encerrar o dia')}
      </Button>
    </div>
  )
}

export default function Hoje() {
  const now = useNow()
  const data = useTodayData()
  const dayClosing = useDayClosing()
  const projectCtx = useActiveProject()
  const projectData = useProjectData(projectCtx.projectId)

  const metrics = useMemo(
    () => computeTodayMetrics(data.today, data.todos, data.todosOk, now),
    [data.today, data.todos, data.todosOk, now],
  )

  const goalText =
    data.goal?.objetivo?.trim() ||
    t('Sem meta para hoje. Adicione suas prioridades abaixo para montar o foco do dia.')

  const metaLoading = data.loading && !data.goal

  return (
    <div className="min-w-0 space-y-4">
      <PageHeader
        title={t('Hoje')}
        description={formatLongDate(now)}
        actions={
          <>
            <Button as={Link} to="/dashboard" variant="secondary" size="sm">
              <Icon name="dashboard" size={14} />
              {t('Visão geral')}
            </Button>
            <Button as={Link} to="/calendario" variant="secondary" size="sm">
              <Icon name="calendar" size={14} />
              {t('Calendário')}
            </Button>
            <Button as={Link} to="/todos?tab=nota" variant="secondary" size="sm">
              <Icon name="edit" size={14} />
              {t('Nota do dia')}
            </Button>
            <Button as={Link} to="/reunioes" variant="primary" size="sm">
              <Icon name="mic" size={14} />
              {t('Gravar reunião')}
            </Button>
          </>
        }
      />

      <DayClosingBanner now={now} dayClosing={dayClosing} />

      <Card padding="lg">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex min-w-0 items-center gap-2.5">
            <span
              aria-hidden="true"
              className="grid h-control-lg w-control-lg shrink-0 place-items-center rounded-md bg-accent-soft text-accent"
            >
              <Icon name="target" size={18} />
            </span>
            <div className="min-w-0">
              <SectionTitle>{t('Objetivo do dia')}</SectionTitle>
              <p className="mt-0.5 text-xs text-fg-muted">{t('Foco principal para hoje')}</p>
            </div>
          </div>
          {data.goal?.cached ? (
            <Badge variant="neutral" size="sm">
              {t('salva hoje')}
            </Badge>
          ) : null}
        </div>

        <div className="mt-3">
          {metaLoading ? (
            <div className="space-y-2" aria-hidden="true">
              <Skeleton w="w-full" h="h-5" />
              <Skeleton w="w-2/3" h="h-5" />
            </div>
          ) : (
            <p className="break-words text-lg font-semibold leading-snug text-fg">{goalText}</p>
          )}
          {data.goalError ? (
            <p role="alert" className="mt-2 text-xs text-danger">
              {tf('Não foi possível carregar a meta do dia: {erro}', { erro: data.goalError })}
            </p>
          ) : null}
        </div>
      </Card>

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <StatCard
          label={t('Fechados hoje')}
          value={metaLoading ? <Skeleton w="w-10" h="h-6" /> : metrics.closed}
          icon={<Icon name="check" size={18} />}
          tone="success"
        />
        <StatCard
          label={t('Em aberto hoje')}
          value={metaLoading ? <Skeleton w="w-10" h="h-6" /> : metrics.open}
          icon={<Icon name="clock" size={18} />}
          tone="accent"
        />
        <StatCard
          label={t('Atrasados')}
          value={metaLoading ? <Skeleton w="w-10" h="h-6" /> : metrics.overdue}
          icon={<Icon name="activity" size={18} />}
          tone="danger"
        />
        <StatCard
          label={t('Total de hoje')}
          value={metaLoading ? <Skeleton w="w-10" h="h-6" /> : metrics.total}
          icon={<Icon name="layers" size={18} />}
          tone="neutral"
        />
      </div>

      <div className="grid gap-4 xl:grid-cols-3">
        <div className="min-w-0 space-y-4 xl:col-span-2">
          <FocusCard data={data} now={now} />
          <AgendaCard data={data} now={now} />
        </div>

        <div className="min-w-0 space-y-4">
          <MeetingsCard />
          <CodeCard projectCtx={projectCtx} projectData={projectData} />
          <BoardCard projectCtx={projectCtx} projectData={projectData} />
          <ContextCard projectCtx={projectCtx} />
        </div>
      </div>
    </div>
  )
}
