import KanbanColumn from './KanbanColumn.jsx'

// Container do kanban: empilha colunas no mobile e vira trilho horizontal
// com scroll/snap no desktop (sem overflow da página).
export default function KanbanBoard({
  columns,
  allColumns,
  sprints,
  expandedCols,
  onExpandColumn,
  newTitles,
  onNewTitleChange,
  onAddTask,
  onOpen,
  onAdvance,
  onArchive,
  onAssignSprint,
  onAssignTask,
  sprintOptionsFor,
  assigneeOptionsFor,
  overdueFor,
}) {
  const originalById = new Map((allColumns || []).map((c) => [c.id, c]))
  const sprintById = new Map((sprints || []).map((sp) => [String(sp.id), sp]))
  const sprintNameFor = (task) => {
    if (task.sprintId == null) return ''
    const sp = sprintById.get(String(task.sprintId))
    return sp?.name || String(task.sprintId)
  }

  return (
    <div className="flex flex-col gap-4 md:flex-row md:snap-x md:snap-mandatory md:items-start md:gap-3 md:overflow-x-auto md:pb-3">
      {columns.map((col, i) => (
        <KanbanColumn
          key={col.id}
          col={col}
          index={i}
          original={originalById.get(col.id)}
          expanded={Boolean(expandedCols[col.id])}
          onExpand={() => onExpandColumn(col.id)}
          newTitle={newTitles[col.id] || ''}
          onNewTitleChange={(v) => onNewTitleChange(col.id, v)}
          onAddTask={() => onAddTask(col.id)}
          onOpen={onOpen}
          onAdvance={onAdvance}
          onArchive={onArchive}
          onAssignSprint={onAssignSprint}
          onAssignTask={onAssignTask}
          sprintOptionsFor={sprintOptionsFor}
          assigneeOptionsFor={assigneeOptionsFor}
          sprintNameFor={sprintNameFor}
          overdueFor={overdueFor}
        />
      ))}
    </div>
  )
}
