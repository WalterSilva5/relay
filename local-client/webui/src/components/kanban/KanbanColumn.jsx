import { t, tf } from '../../i18n'
import Icon from '../Icon.jsx'
import { Badge, Button, Card, EmptyState, Input } from '../../ui'
import KanbanCard from './KanbanCard.jsx'

const DOT_CLASS = ['bg-accent', 'bg-success', 'bg-warning', 'bg-danger']

export default function KanbanColumn({
  col,
  index,
  original,
  expanded,
  onExpand,
  newTitle,
  onNewTitleChange,
  onAddTask,
  onOpen,
  onAdvance,
  onArchive,
  onAssignSprint,
  onAssignTask,
  sprintOptionsFor,
  assigneeOptionsFor,
  sprintNameFor,
  overdueFor,
}) {
  const wipOver = Boolean(original?.wipLimit && original.tasks.length > original.wipLimit)
  const countText = original?.wipLimit
    ? `${col.tasks.length}/${original.wipLimit}`
    : String(col.tasks.length)
  const limite = expanded ? col.tasks.length : 20
  const visiveis = col.tasks.slice(0, limite)

  return (
    <Card
      padding="none"
      className="flex max-h-[78vh] w-full min-w-0 snap-start flex-col overflow-hidden md:w-80 md:shrink-0"
    >
      <div className="sticky top-0 z-10 flex items-center gap-2 border-b border-border bg-surface-2/95 px-3 py-2.5 backdrop-blur">
        <span aria-hidden="true" className={`size-2 shrink-0 rounded-full ${DOT_CLASS[index % DOT_CLASS.length]}`} />
        <h2 className="min-w-0 flex-1 truncate text-sm font-semibold text-fg" title={col.name}>{col.name}</h2>
        {wipOver && (
          <Badge variant="warning" size="sm" title={t('Acima do WIP')}>WIP</Badge>
        )}
        <Badge variant={wipOver ? 'danger' : 'neutral'} title={wipOver ? t('Acima do WIP') : undefined}>
          {countText}
        </Badge>
      </div>

      <div className="flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto p-2.5">
        {col.tasks.length === 0 && (
          <EmptyState title={t('Vazio')} description={t('Sem tarefas nesta coluna.')} className="py-4" />
        )}

        {visiveis.map((task) => (
          <KanbanCard
            key={task.id}
            task={task}
            colDone={Boolean(col.isDone)}
            sprintName={sprintNameFor(task)}
            onOpen={onOpen}
            onAdvance={onAdvance}
            onArchive={onArchive}
            onAssignSprint={onAssignSprint}
            onAssignTask={onAssignTask}
            sprintOptions={sprintOptionsFor(task)}
            assigneeOptions={assigneeOptionsFor(task)}
            overdue={overdueFor(task)}
          />
        ))}

        {!expanded && col.tasks.length > 20 && (
          <Button variant="ghost" size="sm" className="w-full" onClick={onExpand}>
            {tf('Mostrar mais {n}', { n: col.tasks.length - 20 })}
          </Button>
        )}
      </div>

      <div className="flex items-center gap-1.5 border-t border-border bg-surface-2/70 p-2.5">
        <Input
          size="sm"
          placeholder={t('Nova tarefa...')}
          aria-label={t('Nova tarefa...')}
          value={newTitle || ''}
          onChange={(e) => onNewTitleChange(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && onAddTask()}
        />
        <Button size="sm" iconOnly aria-label={t('Adicionar')} title={t('Adicionar')} onClick={onAddTask}>
          <Icon name="plus" size={16} />
        </Button>
      </div>
    </Card>
  )
}
