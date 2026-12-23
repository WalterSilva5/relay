import { useEffect, useState } from 'react'
import {
  askCodeReviewQuestion,
  deleteCodeReviewQuestion,
  listCodeReviewQuestions,
  updateCodeReviewQuestion,
} from '../../api'
import { t, tf } from '../../i18n'
import {
  Badge, Button, Checkbox, EmptyState, Field, SegmentedControl, Skeleton, Textarea, useToast,
} from '../../ui'
import { errorMessage, formatDateTime } from './utils.js'

export default function QuestionsPanel({ projectId, sessionId, files = [], currentFile }) {
  const [questions, setQuestions] = useState([])
  const [loading, setLoading] = useState(false)
  const [loadError, setLoadError] = useState('')
  const [filter, setFilter] = useState('session')
  const [scope, setScope] = useState(currentFile ? 'file' : 'session')
  const [questionText, setQuestionText] = useState('')
  const [includeInReport, setIncludeInReport] = useState(true)
  const [asking, setAsking] = useState(false)
  const [askError, setAskError] = useState('')
  const [busy, setBusy] = useState({})
  const toast = useToast()

  useEffect(() => {
    if (!projectId || !sessionId) return undefined
    let cancelled = false
    setLoading(true)
    setLoadError('')
    listCodeReviewQuestions(projectId, sessionId)
      .then((list) => {
        if (cancelled) return
        setQuestions(Array.isArray(list) ? list : (list?.questions || list?.items || []))
      })
      .catch((e) => {
        if (!cancelled) setLoadError(errorMessage(e))
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => { cancelled = true }
  }, [projectId, sessionId])

  const ask = async () => {
    const question = questionText.trim()
    if (!question || asking) return
    setAsking(true)
    setAskError('')
    try {
      const created = await askCodeReviewQuestion(projectId, sessionId, {
        question,
        fileId: scope === 'file' ? (currentFile?.id ?? null) : null,
        includeInReport,
      })
      if (created && created.id != null) {
        setQuestions((prev) => [...prev, created])
      } else {
        const list = await listCodeReviewQuestions(projectId, sessionId)
        setQuestions(Array.isArray(list) ? list : (list?.questions || list?.items || []))
      }
      setQuestionText('')
      toast({ title: t('Pergunta enviada.'), tone: 'success' })
    } catch (e) {
      const msg = errorMessage(e)
      setAskError(msg)
      toast({ title: msg, tone: 'danger' })
    } finally {
      setAsking(false)
    }
  }

  const patchQuestion = async (question, body) => {
    setBusy((prev) => ({ ...prev, [question.id]: true }))
    try {
      const updated = await updateCodeReviewQuestion(projectId, sessionId, question.id, body)
      setQuestions((prev) => prev.map((item) => {
        if (item.id !== question.id) return item
        const extra = updated && typeof updated === 'object' && !Array.isArray(updated) && updated.id === question.id
          ? updated
          : {}
        return { ...item, ...body, ...extra }
      }))
    } catch (e) {
      toast({ title: errorMessage(e), tone: 'danger' })
    } finally {
      setBusy((prev) => {
        const next = { ...prev }
        delete next[question.id]
        return next
      })
    }
  }

  const removeQuestion = async (question) => {
    setBusy((prev) => ({ ...prev, [question.id]: true }))
    try {
      await deleteCodeReviewQuestion(projectId, sessionId, question.id)
      setQuestions((prev) => prev.filter((item) => item.id !== question.id))
    } catch (e) {
      toast({ title: errorMessage(e), tone: 'danger' })
    } finally {
      setBusy((prev) => {
        const next = { ...prev }
        delete next[question.id]
        return next
      })
    }
  }

  const visible = questions
    .filter((q) => filter === 'session' || q.fileId === currentFile?.id)
    .slice()
    .sort((a, b) => {
      const aCurrent = currentFile && a.fileId === currentFile.id ? 0 : 1
      const bCurrent = currentFile && b.fileId === currentFile.id ? 0 : 1
      if (aCurrent !== bCurrent) return aCurrent - bCurrent
      return String(a.createdAt || '').localeCompare(String(b.createdAt || ''))
    })

  const filePathFor = (fileId) => {
    if (fileId == null) return ''
    const found = files.find((f) => f.id === fileId)
    return found ? found.path : `#${fileId}`
  }

  return (
    <div className="space-y-3">
      <div className="space-y-2 rounded-md border border-border bg-surface-2 p-3">
        {currentFile && (
          <SegmentedControl
            size="sm"
            ariaLabel={t('Contexto da pergunta')}
            value={scope}
            onChange={setScope}
            options={[
              { value: 'file', label: t('Este arquivo') },
              { value: 'session', label: t('Sessão') },
            ]}
          />
        )}
        <Field label={t('Perguntar sobre a revisão')}>
          <Textarea
            rows={2}
            value={questionText}
            onChange={(e) => setQuestionText(e.target.value)}
            placeholder={t('Ex.: essa mudança altera o contrato com o app?')}
            aria-label={t('Perguntar sobre a revisão')}
            disabled={asking}
          />
        </Field>
        <p className="text-xs text-fg-muted">
          {scope === 'file' && currentFile
            ? tf('A pergunta usa o arquivo {path} como contexto.', { path: currentFile.path })
            : t('A pergunta será feita sobre a revisão inteira.')}
        </p>
        {askError && (
          <p role="alert" className="text-xs text-danger">{askError}</p>
        )}
        <div className="flex flex-wrap items-center justify-between gap-2">
          <Checkbox
            label={t('Incluir no relatório')}
            checked={includeInReport}
            onCheckedChange={(value) => setIncludeInReport(value === true)}
            disabled={asking}
          />
          <Button onClick={ask} loading={asking} disabled={asking || !questionText.trim()}>
            {t('Perguntar')}
          </Button>
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2">
        <SegmentedControl
          size="sm"
          ariaLabel={t('Filtrar perguntas')}
          value={filter}
          onChange={setFilter}
          options={[
            { value: 'session', label: t('Sessão') },
            { value: 'file', label: t('Este arquivo') },
          ]}
        />
        <span className="text-xs tabular-nums text-fg-muted">
          {visible.length}/{questions.length}
        </span>
      </div>

      {loading ? (
        <div className="space-y-2" aria-busy="true">
          <Skeleton h="h-16" />
          <Skeleton h="h-16" />
        </div>
      ) : loadError ? (
        <div
          role="alert"
          className="rounded-md border border-danger/30 bg-danger-soft px-3 py-2 text-sm text-danger"
        >
          {loadError}
        </div>
      ) : visible.length === 0 ? (
        <EmptyState
          icon={<span aria-hidden="true">?</span>}
          title={t('Nenhuma pergunta ainda.')}
          description={t('Pergunte à IA sobre o diff ou sobre a revisão inteira.')}
          className="py-6"
        />
      ) : (
        <div className="space-y-2">
          {visible.map((question) => {
            const isBusy = !!busy[question.id]
            const pathLabel = question.fileId != null ? filePathFor(question.fileId) : ''
            return (
              <div key={question.id} className="rounded-md border border-border bg-surface-2 p-3">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="min-w-0 flex-1">
                    <p className="whitespace-pre-wrap break-words text-sm font-medium text-fg">
                      {question.question}
                    </p>
                    {pathLabel && (
                      <p
                        className="mt-0.5 truncate font-mono text-xs text-fg-muted"
                        title={pathLabel}
                      >
                        {pathLabel}
                      </p>
                    )}
                    {question.createdAt && (
                      <p className="mt-0.5 text-xs text-fg-muted">
                        {formatDateTime(question.createdAt)}
                      </p>
                    )}
                  </div>
                  <Badge variant={question.includeInReport ? 'accent' : 'neutral'}>
                    {question.includeInReport ? t('no relatório') : t('fora do relatório')}
                  </Badge>
                </div>
                <div className="mt-2 rounded border border-border bg-surface p-2">
                  {question.answerMd ? (
                    <p className="whitespace-pre-wrap break-words text-sm text-fg">
                      {question.answerMd}
                    </p>
                  ) : (
                    <p className="text-sm text-fg-muted">{t('Sem resposta ainda.')}</p>
                  )}
                </div>
                <div className="mt-2 flex flex-wrap items-center gap-2">
                  <Checkbox
                    label={t('Incluir no relatório')}
                    checked={!!question.includeInReport}
                    onCheckedChange={(value) => patchQuestion(question, { includeInReport: value === true })}
                    disabled={isBusy}
                  />
                  <span className="min-w-0 flex-1" />
                  {question.model && (
                    <span className="text-xs text-fg-muted">{question.model}</span>
                  )}
                  <Button
                    size="sm"
                    variant="ghost"
                    className="text-danger"
                    loading={isBusy}
                    disabled={isBusy}
                    onClick={() => removeQuestion(question)}
                  >
                    {t('Excluir')}
                  </Button>
                </div>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
