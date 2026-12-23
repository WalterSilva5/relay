import { Fragment, useMemo, useState } from 'react'
import clsx from 'clsx'
import { t } from '../../i18n'
import Icon from '../Icon.jsx'
import { Badge, Button, EmptyState, Skeleton, Textarea } from '../../ui'
import { errorMessage, fileStatusMeta, normSide } from './utils.js'

export default function DiffViewer({
  file,
  diffState,
  comments = [],
  commentsLoading = false,
  onCreateComment,
  onUpdateComment,
  onDeleteComment,
  onRetry,
}) {
  const [openKey, setOpenKey] = useState(null)
  const [commentBody, setCommentBody] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [formError, setFormError] = useState('')
  const [busyComments, setBusyComments] = useState({})

  const commentsByLine = useMemo(() => {
    const map = new Map()
    for (const comment of comments) {
      if (!file || comment.fileId !== file.id) continue
      const key = `${normSide(comment.side)}:${comment.line}`
      if (!map.has(key)) map.set(key, [])
      map.get(key).push(comment)
    }
    return map
  }, [comments, file])

  if (!file) return null

  const status = fileStatusMeta(file.status)
  const loading = diffState?.loading
  const error = diffState?.error
  const data = diffState?.data
  const hunks = data?.hunks || []
  const binary = data?.binary || file.isBinary
  const notice = data?.notice

  const toggleOpen = (key) => {
    setOpenKey((prev) => (prev === key ? null : key))
    setCommentBody('')
    setFormError('')
  }

  const submitComment = async (key) => {
    const body = commentBody.trim()
    if (!body || submitting) return
    const [side, lineStr] = key.split(':')
    const line = Number(lineStr)
    setSubmitting(true)
    setFormError('')
    try {
      const created = await onCreateComment?.(file.id, { side, line, body })
      if (created) {
        setOpenKey(null)
        setCommentBody('')
      } else {
        setFormError(t('Não foi possível salvar o comentário.'))
      }
    } catch (e) {
      setFormError(errorMessage(e))
    } finally {
      setSubmitting(false)
    }
  }

  const markBusy = (id, value) => {
    setBusyComments((prev) => {
      const next = { ...prev }
      if (value) next[id] = true
      else delete next[id]
      return next
    })
  }

  const toggleResolved = async (comment) => {
    markBusy(comment.id, true)
    try {
      await onUpdateComment?.(comment.id, { resolved: !comment.resolved })
    } catch {
      // o erro é exibido pelo componente pai
    } finally {
      markBusy(comment.id, false)
    }
  }

  const removeComment = async (id) => {
    markBusy(id, true)
    try {
      await onDeleteComment?.(id)
    } catch {
      // o erro é exibido pelo componente pai
    } finally {
      markBusy(id, false)
    }
  }

  return (
    <div className="min-w-0">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant={status.variant}>{status.letter}</Badge>
            <span className="min-w-0 break-all font-mono text-sm font-semibold text-fg">
              {file.path}
            </span>
          </div>
          {file.oldPath && (
            <p className="mt-0.5 break-all text-xs text-fg-muted">
              {t('de')} <span className="font-mono">{file.oldPath}</span>
            </p>
          )}
        </div>
        <div className="flex shrink-0 items-center gap-2 font-mono text-xs">
          <span className="text-success">+{file.additions ?? 0}</span>
          <span className="text-danger">-{file.deletions ?? 0}</span>
        </div>
      </div>

      {commentsLoading && (
        <p className="mt-2 text-xs text-fg-muted">{t('Carregando comentários…')}</p>
      )}

      {loading ? (
        <div className="mt-3 space-y-2" aria-busy="true">
          <Skeleton h="h-6" />
          <Skeleton h="h-32" />
        </div>
      ) : error ? (
        <div
          role="alert"
          className="mt-3 rounded-md border border-danger/30 bg-danger-soft px-3 py-2 text-sm text-danger"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="min-w-0 break-words">{error}</span>
            {onRetry && (
              <Button size="sm" variant="secondary" onClick={onRetry}>
                {t('Tentar novamente')}
              </Button>
            )}
          </div>
        </div>
      ) : (
        <>
          {notice && !binary && (
            <div
              role="status"
              className="mt-3 rounded-md border border-info/30 bg-info-soft px-3 py-2 text-sm text-info"
            >
              {notice}
            </div>
          )}

          {binary ? (
            <EmptyState
              icon={<Icon name="layers" size={18} />}
              title={t('Arquivo binário')}
              description={t('Diff não exibido para arquivo binário.')}
              className="py-6"
            />
          ) : hunks.length === 0 ? (
            <EmptyState
              icon={<Icon name="layers" size={18} />}
              title={t('Sem diff para exibir.')}
              description={t('Nenhuma alteração de texto encontrada para este arquivo.')}
              className="py-6"
            />
          ) : (
            <div className="mt-3 overflow-auto rounded-md border border-border bg-surface">
              <div className="w-max min-w-full font-mono text-xs leading-5">
                {hunks.map((hunk, hunkIndex) => (
                  <div key={hunkIndex}>
                    <div className="flex items-center bg-surface-2 px-3 py-1 text-fg-muted">
                      <span className="whitespace-pre">
                        {hunk.header || `@@ -${hunk.oldStart ?? 0},${hunk.oldLines ?? 0} +${hunk.newStart ?? 0},${hunk.newLines ?? 0} @@`}
                      </span>
                    </div>
                    {(hunk.lines || []).map((line, lineIndex) => {
                      const kind = line.kind || 'context'
                      if (kind === 'meta') {
                        return (
                          <div
                            key={`${hunkIndex}-${lineIndex}`}
                            className="flex bg-surface-2 px-3 py-0.5 text-fg-muted"
                          >
                            <span className="whitespace-pre">{line.text ?? ''}</span>
                          </div>
                        )
                      }

                      const isAdd = kind === 'add'
                      const isDel = kind === 'del'
                      const side = isDel ? 'old' : 'new'
                      const lineNo = isDel ? line.oldLine : line.newLine
                      const key = lineNo != null ? `${side}:${lineNo}` : null
                      const sign = isAdd ? '+' : isDel ? '-' : ' '
                      const rowTone = isAdd
                        ? 'bg-success-soft/60'
                        : isDel
                          ? 'bg-danger-soft/60'
                          : ''
                      const lineComments = key ? (commentsByLine.get(key) || []) : []
                      const isOpen = key && openKey === key

                      return (
                        <Fragment key={`${hunkIndex}-${lineIndex}`}>
                          <div className={clsx('flex items-stretch', rowTone)}>
                            <span className="w-12 shrink-0 select-none pr-2 text-right tabular-nums text-fg-subtle">
                              {isAdd ? '' : line.oldLine ?? ''}
                            </span>
                            <span className="w-12 shrink-0 select-none pr-2 text-right tabular-nums text-fg-subtle">
                              {isDel ? '' : line.newLine ?? ''}
                            </span>
                            <span className="w-4 shrink-0 select-none text-center text-fg-muted">
                              {sign}
                            </span>
                            <span className="flex-1 whitespace-pre pr-2 text-fg">
                              {line.text ?? ''}
                            </span>
                            <span className="flex w-8 shrink-0 items-center justify-center">
                              {key && (
                                <button
                                  type="button"
                                  onClick={() => toggleOpen(key)}
                                  aria-label={t('Comentar nesta linha')}
                                  title={t('Comentar nesta linha')}
                                  aria-expanded={isOpen}
                                  className={clsx(
                                    'inline-flex size-5 items-center justify-center rounded text-fg-muted transition-colors',
                                    'hover:bg-surface hover:text-accent',
                                    'focus-visible:opacity-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/30',
                                    isOpen ? 'bg-surface text-accent opacity-100' : 'opacity-60',
                                  )}
                                >
                                  <Icon name="plus" size={12} />
                                </button>
                              )}
                            </span>
                          </div>

                          {lineComments.map((comment) => {
                            const busy = !!busyComments[comment.id]
                            return (
                              <div
                                key={comment.id}
                                className="border-l-2 border-accent bg-surface-2 px-3 py-2 font-sans text-sm"
                              >
                                <div className="flex flex-wrap items-center justify-between gap-2">
                                  <div className="flex items-center gap-2 text-xs text-fg-muted">
                                    <span className="font-medium text-fg">{t('Você')}</span>
                                    {comment.resolved && (
                                      <Badge variant="success">{t('resolvido')}</Badge>
                                    )}
                                  </div>
                                  <div className="flex items-center gap-1">
                                    <Button
                                      size="sm"
                                      variant="ghost"
                                      loading={busy}
                                      disabled={busy}
                                      onClick={() => toggleResolved(comment)}
                                    >
                                      {comment.resolved ? t('Reabrir') : t('Resolver')}
                                    </Button>
                                    <Button
                                      size="sm"
                                      variant="ghost"
                                      className="text-danger"
                                      loading={busy}
                                      disabled={busy}
                                      onClick={() => removeComment(comment.id)}
                                    >
                                      {t('Excluir')}
                                    </Button>
                                  </div>
                                </div>
                                <p className="mt-1 whitespace-pre-wrap break-words text-fg">
                                  {comment.body}
                                </p>
                              </div>
                            )
                          })}

                          {isOpen && (
                            <div className="border-y border-border bg-surface-2 p-3 font-sans">
                              <Textarea
                                rows={2}
                                value={commentBody}
                                onChange={(e) => setCommentBody(e.target.value)}
                                placeholder={t('Escreva um comentário...')}
                                aria-label={`${t('Comentário na linha')} ${lineNo}`}
                                disabled={submitting}
                              />
                              {formError && (
                                <p role="alert" className="mt-1 text-xs text-danger">
                                  {formError}
                                </p>
                              )}
                              <div className="mt-2 flex flex-wrap items-center gap-2">
                                <Button
                                  size="sm"
                                  loading={submitting}
                                  disabled={submitting || !commentBody.trim()}
                                  onClick={() => submitComment(key)}
                                >
                                  {t('Comentar')}
                                </Button>
                                <Button
                                  size="sm"
                                  variant="ghost"
                                  disabled={submitting}
                                  onClick={() => {
                                    setOpenKey(null)
                                    setCommentBody('')
                                    setFormError('')
                                  }}
                                >
                                  {t('Cancelar')}
                                </Button>
                              </div>
                            </div>
                          )}
                        </Fragment>
                      )
                    })}
                  </div>
                ))}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  )
}
