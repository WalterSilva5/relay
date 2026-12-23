import { t, tf } from '../../i18n'
import { typeLabel, PRIORITY_LABELS } from '../../colors.js'
import Icon from '../Icon.jsx'
import {
  Avatar, Badge, Button, Card, Chip, DropdownMenu, DropdownMenuContent,
  DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuSub,
  DropdownMenuSubContent, DropdownMenuSubTrigger, DropdownMenuTrigger,
} from '../../ui'

const TYPE_VARIANT = {
  FEATURE: 'accent',
  BUG: 'danger',
  TECH_DEBT: 'warning',
  IMPROVEMENT: 'success',
  CHORE: 'neutral',
}
const PRIORITY_VARIANT = {
  LOW: 'neutral',
  MEDIUM: 'accent',
  HIGH: 'warning',
  URGENT: 'danger',
}
const PRIORITY_BAR = {
  LOW: 'bg-border-strong',
  MEDIUM: 'bg-accent',
  HIGH: 'bg-warning',
  URGENT: 'bg-danger',
}

function formatarData(iso) {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  return d.toLocaleDateString(undefined, { day: '2-digit', month: '2-digit' })
}

export default function KanbanCard({
  task,
  colDone,
  sprintName,
  onOpen,
  onAdvance,
  onArchive,
  onAssignSprint,
  onAssignTask,
  sprintOptions,
  assigneeOptions,
  overdue,
}) {
  const diasParado = task.updatedAt
    ? Math.floor((Date.now() - new Date(task.updatedAt).getTime()) / 86400000)
    : 0
  const parado = !colDone && diasParado >= 3
  const epics = task.epics || []
  const labels = task.labels || []
  const extraBadges = Math.max(0, epics.length - 2) + Math.max(0, labels.length - 2)

  return (
    <Card
      padding="sm"
      role="button"
      tabIndex={0}
      onClick={() => onOpen(task)}
      onKeyDown={(e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault()
          onOpen(task)
        }
      }}
      className="group relative cursor-pointer overflow-hidden pl-3.5 transition hover:border-border-strong hover:shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/35"
      title={`${typeLabel(task.type)} · ${t('Prioridade')}: ${PRIORITY_LABELS[task.priority] || task.priority}${task.isLocal ? ' · ' + t('tarefa local') : ''}`}
    >
      <span
        aria-hidden="true"
        className={`absolute inset-y-0 left-0 w-0.5 ${PRIORITY_BAR[task.priority] || 'bg-border'}`}
      />

      <div className="flex items-start justify-between gap-2">
        <div className="flex min-w-0 flex-wrap items-center gap-1">
          <span className="font-mono text-xs text-fg-subtle">{task.code}</span>
          {task.isLocal && (
            <Badge variant="warning" size="sm" title={t('Tarefa local: não sincroniza com o board externo')}>
              {t('LOCAL')}
            </Badge>
          )}
        </div>
        <div className="flex shrink-0 items-center gap-1">
          <Badge
            variant={PRIORITY_VARIANT[task.priority] || 'neutral'}
            size="sm"
            title={`${t('Prioridade')}: ${PRIORITY_LABELS[task.priority] || task.priority}`}
          >
            {PRIORITY_LABELS[task.priority] || task.priority}
          </Badge>
          <div onClick={(e) => e.stopPropagation()} onKeyDown={(e) => e.stopPropagation()}>
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button
                  variant="ghost"
                  size="sm"
                  iconOnly
                  aria-label={t('Ações do card')}
                  title={t('Ações do card')}
                >
                  <Icon name="menu" size={14} />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end">
                <DropdownMenuLabel>{task.code}</DropdownMenuLabel>
                <DropdownMenuItem onSelect={() => onOpen(task)}>
                  <Icon name="edit" size={14} />
                  {t('Abrir detalhes')}
                </DropdownMenuItem>
                <DropdownMenuSeparator />
                <DropdownMenuSub>
                  <DropdownMenuSubTrigger>
                    <Icon name="calendar" size={14} />
                    {t('Sprint')}
                  </DropdownMenuSubTrigger>
                  <DropdownMenuSubContent>
                    {sprintOptions.map((opt) => (
                      <DropdownMenuItem
                        key={String(opt.value)}
                        onSelect={() => onAssignSprint(task, opt.value === '__backlog__' ? '' : opt.value)}
                      >
                        {String(opt.value) === String(task.sprintId ?? '__backlog__')
                          ? <Icon name="check" size={13} className="shrink-0 text-accent" />
                          : <span className="size-3.5 shrink-0" />}
                        <span className="truncate">{opt.label}</span>
                      </DropdownMenuItem>
                    ))}
                  </DropdownMenuSubContent>
                </DropdownMenuSub>
                <DropdownMenuSub>
                  <DropdownMenuSubTrigger>
                    <Icon name="users" size={14} />
                    {t('Responsável')}
                  </DropdownMenuSubTrigger>
                  <DropdownMenuSubContent>
                    {assigneeOptions.map((opt) => (
                      <DropdownMenuItem
                        key={String(opt.value)}
                        onSelect={() => onAssignTask(task, opt.value === '__none__' ? '' : opt.value)}
                      >
                        {String(opt.value) === String(task.assignee || '__none__')
                          ? <Icon name="check" size={13} className="shrink-0 text-accent" />
                          : <span className="size-3.5 shrink-0" />}
                        <span className="truncate">{opt.label}</span>
                      </DropdownMenuItem>
                    ))}
                  </DropdownMenuSubContent>
                </DropdownMenuSub>
                {colDone && (
                  <>
                    <DropdownMenuSeparator />
                    <DropdownMenuItem onSelect={() => onArchive(task)}>
                      <Icon name="folder" size={14} />
                      {t('Arquivar')}
                    </DropdownMenuItem>
                  </>
                )}
              </DropdownMenuContent>
            </DropdownMenu>
          </div>
        </div>
      </div>

      <h3
        className="mt-1.5 line-clamp-2 break-words text-md font-semibold leading-snug text-fg"
        title={task.title}
      >
        {task.title}
      </h3>

      {(epics.length > 0 || labels.length > 0 || task.type) && (
        <div className="mt-2 flex flex-wrap items-center gap-1">
          {task.type && (
            <Badge variant={TYPE_VARIANT[task.type] || 'neutral'} size="sm" title={t('Tipo da tarefa')}>
              {typeLabel(task.type)}
            </Badge>
          )}
          {epics.slice(0, 2).map((ep) => (
            <Badge key={ep.id} variant="outline" size="sm" title={ep.name}>
              {ep.name}
            </Badge>
          ))}
          {labels.slice(0, 2).map((lb) => (
            <Chip key={lb.id} dot>{lb.name}</Chip>
          ))}
          {extraBadges > 0 && <Badge variant="neutral" size="sm">+{extraBadges}</Badge>}
        </div>
      )}

      <div className="mt-2.5 flex flex-wrap items-center gap-1.5 text-xs text-fg-muted">
        {task.dueDate && (
          <span
            className={`inline-flex items-center gap-1 rounded-md border px-1.5 py-0.5 text-xs ${
              overdue
                ? 'border-danger/40 bg-danger-soft font-semibold text-danger'
                : 'border-border bg-surface-2 text-fg-muted'
            }`}
            title={new Date(task.dueDate).toLocaleDateString()}
          >
            <Icon name="calendar" size={12} />
            {formatarData(task.dueDate)}
          </span>
        )}
        {sprintName && (
          <span
            className="inline-flex min-w-0 max-w-full items-center rounded-md border border-border bg-surface-2 px-1.5 py-0.5 text-xs text-fg-muted"
            title={sprintName}
          >
            <span className="truncate">{sprintName}</span>
          </span>
        )}
        {task.assignee && (
          <span className="inline-flex min-w-0 items-center gap-1" title={task.assignee}>
            <Avatar name={task.assignee} size="sm" />
            <span className="max-w-28 truncate text-xs text-fg-muted">{task.assignee}</span>
          </span>
        )}
        {parado && !colDone && (
          <span className="inline-flex items-center rounded-md border border-warning/30 bg-warning-soft px-1.5 py-0.5 text-xs font-semibold text-warning">
            {tf('{n}d parado', { n: diasParado })}
          </span>
        )}
      </div>

      <div className="mt-3 flex items-center justify-end gap-2 border-t border-border pt-2.5" onClick={(e) => e.stopPropagation()} onKeyDown={(e) => e.stopPropagation()}>
        {!colDone ? (
          <Button variant="secondary" size="sm" onClick={() => onAdvance(task)}>
            {t('Mover →')}
          </Button>
        ) : (
          <Button variant="secondary" size="sm" onClick={() => onArchive(task)}>
            {t('Arquivar')}
          </Button>
        )}
      </div>
    </Card>
  )
}
