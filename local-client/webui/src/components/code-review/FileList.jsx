import { useMemo, useState } from 'react'
import clsx from 'clsx'
import { t } from '../../i18n'
import { Badge, Card, CardHeader, SearchInput } from '../../ui'
import { deltaState, fileStatusMeta, verdictVariant } from './utils.js'

const FILTERS = [
  { value: 'all', label: 'Todos' },
  { value: 'pending', label: 'Pendentes' },
  { value: 'reviewed', label: 'Revisados' },
  { value: 'findings', label: 'Com achados' },
  { value: 'ignored', label: 'Ignorados' },
]

const DELTA_LABELS = {
  changed: 'mudou',
  added: 'adicionado',
  removed: 'removido',
}

const DELTA_VARIANTS = {
  changed: 'warning',
  added: 'success',
  removed: 'danger',
}

function matchesFilter(file, filter, delta) {
  if (filter === 'pending') return !file.reviewedByUser && !file.ignored
  if (filter === 'reviewed') return !!file.reviewedByUser
  if (filter === 'findings') return (file.aiFindings || []).length > 0
  if (filter === 'ignored') return !!file.ignored
  if (filter === 'changed') {
    const state = deltaState(file, delta)
    return state === 'changed' || state === 'added' || state === 'removed'
  }
  return true
}

export default function FileList({ files = [], selectedFileId, onSelect, delta }) {
  const [filter, setFilter] = useState('all')
  const [query, setQuery] = useState('')

  const filters = useMemo(() => {
    if (delta) return [...FILTERS, { value: 'changed', label: 'Alterados na rodada' }]
    return FILTERS
  }, [delta])

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    return files.filter((file) => {
      if (!matchesFilter(file, filter, delta)) return false
      if (!q) return true
      return (file.path || '').toLowerCase().includes(q)
        || (file.oldPath || '').toLowerCase().includes(q)
    })
  }, [files, filter, delta, query])

  return (
    <Card padding="sm">
      <CardHeader
        title={t('Arquivos')}
        action={
          <span className="text-xs tabular-nums text-fg-muted">
            {filtered.length}/{files.length}
          </span>
        }
      />
      <div className="mt-3">
        <SearchInput
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder={t('Buscar arquivo...')}
          aria-label={t('Buscar arquivo...')}
        />
      </div>
      <div className="mt-2 flex flex-wrap gap-1.5">
        {filters.map((item) => (
          <button
            key={item.value}
            type="button"
            aria-pressed={filter === item.value}
            onClick={() => setFilter(item.value)}
            className={clsx(
              'rounded-full border px-2.5 py-1 text-xs font-medium transition-colors',
              'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/30',
              filter === item.value
                ? 'border-accent bg-accent-soft text-accent'
                : 'border-border bg-surface text-fg-muted hover:bg-surface-2 hover:text-fg',
            )}
          >
            {t(item.label)}
          </button>
        ))}
      </div>

      {files.length === 0 ? (
        <p className="mt-4 text-sm text-fg-muted">{t('Nenhum arquivo na revisão.')}</p>
      ) : filtered.length === 0 ? (
        <p className="mt-4 text-sm text-fg-muted">{t('Nenhum arquivo com esses filtros.')}</p>
      ) : (
        <div className="mt-3 max-h-[70vh] space-y-1.5 overflow-auto pr-1">
          {filtered.map((file) => {
            const status = fileStatusMeta(file.status)
            const selected = file.id === selectedFileId
            const dState = deltaState(file, delta)
            const deltaLabel = DELTA_LABELS[dState]
            return (
              <button
                key={file.id}
                type="button"
                onClick={() => onSelect?.(file.id)}
                aria-pressed={selected}
                title={file.path}
                className={clsx(
                  'block w-full rounded-md border px-2.5 py-2 text-left transition-colors',
                  'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/30',
                  selected
                    ? 'border-accent bg-accent-soft/60'
                    : 'border-border bg-surface hover:bg-surface-2',
                )}
              >
                <div className="flex items-start gap-2">
                  <Badge variant={status.variant} className="mt-0.5 shrink-0">
                    {status.letter}
                  </Badge>
                  <span className="min-w-0 flex-1 truncate text-sm font-medium text-fg">
                    {file.path}
                  </span>
                </div>
                <div className="mt-1 flex flex-wrap items-center gap-1.5 pl-7 text-xs">
                  <span className="font-mono text-success">+{file.additions ?? 0}</span>
                  <span className="font-mono text-danger">-{file.deletions ?? 0}</span>
                  {file.aiStatus === 'done' && file.aiVerdict && (
                    <Badge variant={verdictVariant(file.aiVerdict)} className="max-w-40">
                      <span className="truncate">{file.aiVerdict}</span>
                    </Badge>
                  )}
                  {file.aiStatus === 'done' && !file.aiVerdict && (
                    <Badge variant="accent">{t('IA')}</Badge>
                  )}
                  {file.reviewedByUser && <Badge variant="success">{t('revisado')}</Badge>}
                  {file.ignored && <Badge variant="neutral">{t('ignorado')}</Badge>}
                  {deltaLabel && (
                    <Badge variant={DELTA_VARIANTS[dState] || 'neutral'}>{t(deltaLabel)}</Badge>
                  )}
                  {file.isBinary && <Badge variant="outline">{t('binário')}</Badge>}
                </div>
                {file.oldPath && (
                  <p className="mt-1 truncate pl-7 text-xs text-fg-muted" title={file.oldPath}>
                    {t('de')} {file.oldPath}
                  </p>
                )}
              </button>
            )
          })}
        </div>
      )}
    </Card>
  )
}
