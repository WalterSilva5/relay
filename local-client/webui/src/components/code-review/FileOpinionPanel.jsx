import { useEffect, useState } from 'react'
import clsx from 'clsx'
import { t } from '../../i18n'
import Icon from '../Icon.jsx'
import { Badge, Button, Card, EmptyState, Field, Select, Tabs, Textarea, useToast } from '../../ui'
import QuestionsPanel from './QuestionsPanel.jsx'
import {
  CODE_REVIEW_LENSES,
  errorMessage,
  findingVariant,
  formatDateTime,
  verdictVariant,
} from './utils.js'

function lensLabel(value) {
  const found = CODE_REVIEW_LENSES.find((item) => item.value === value)
  return t(found ? found.label : String(value || ''))
}

export default function FileOpinionPanel({
  projectId,
  sessionId,
  session,
  file,
  defaultLens = 'default',
  aiBusy = false,
  fileError = '',
  onPatchFile,
  onReviewFile,
}) {
  const effectiveLens = (current, fileObj) => (
    fileObj?.aiStatus === 'done' && fileObj?.aiLens
      ? fileObj.aiLens
      : (defaultLens || 'default')
  )
  const [lens, setLens] = useState(effectiveLens(null, file))
  const [userOpinion, setUserOpinion] = useState(file?.userOpinion || '')
  const [tab, setTab] = useState('ai')
  const [actionBusy, setActionBusy] = useState('')
  const [savingOpinion, setSavingOpinion] = useState(false)
  const [dismissBusy, setDismissBusy] = useState(null)
  const toast = useToast()

  useEffect(() => {
    setLens(effectiveLens(null, file))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [file?.id, defaultLens])

  useEffect(() => {
    setUserOpinion(file?.userOpinion || '')
  }, [file?.id, file?.userOpinion])

  if (!file) return null

  const findings = Array.isArray(file.aiFindings) ? file.aiFindings : []
  const suggestions = Array.isArray(file.aiSuggestions) ? file.aiSuggestions : []
  const lensOptions = CODE_REVIEW_LENSES.map((item) => ({ value: item.value, label: t(item.label) }))

  const runPatch = async (which, body, successMessage) => {
    setActionBusy(which)
    try {
      const updated = await onPatchFile(file.id, body)
      if (updated && successMessage) {
        toast({ title: successMessage, tone: 'success' })
      }
      return updated
    } finally {
      setActionBusy('')
    }
  }

  const toggleReviewed = () => {
    const next = !file.reviewedByUser
    runPatch(
      'reviewed',
      { reviewedByUser: next },
      next ? t('Arquivo marcado como revisado.') : t('Revisão do arquivo reaberta.'),
    )
  }

  const toggleIgnored = () => {
    const next = !file.ignored
    runPatch(
      'ignored',
      { ignored: next },
      next ? t('Arquivo ignorado.') : t('Arquivo reincluído.'),
    )
  }

  const saveOpinion = async () => {
    setSavingOpinion(true)
    try {
      const updated = await onPatchFile(file.id, { userOpinion })
      if (updated) toast({ title: t('Opinião salva.'), tone: 'success' })
    } finally {
      setSavingOpinion(false)
    }
  }

  const toggleDismiss = async (finding) => {
    const currentDismissed = findings
      .filter((item) => item.dismissed)
      .map((item) => item.id)
      .filter((id) => id != null)
    const next = finding.dismissed
      ? currentDismissed.filter((id) => id !== finding.id)
      : [...new Set([...currentDismissed, finding.id])]
    setDismissBusy(finding.id ?? 'finding')
    try {
      const updated = await onPatchFile(file.id, { dismissedFindingIds: next })
      if (updated) {
        toast({
          title: finding.dismissed ? t('Achado reativado.') : t('Achado descartado.'),
          tone: 'success',
        })
      }
    } finally {
      setDismissBusy(null)
    }
  }

  const reviewWithAI = () => {
    onReviewFile(file.id, { lens, force: file.aiStatus === 'done' })
  }

  const errorToShow = fileError || (file.aiStatus === 'error' ? (file.aiError || '') : '')

  const renderAIPanel = () => {
    if (file.aiStatus === 'error' && !file.aiOpinion && !file.aiSummary && !file.aiVerdict) {
      return (
        <div
          role="alert"
          className="rounded-md border border-danger/30 bg-danger-soft px-3 py-2 text-sm text-danger"
        >
          {file.aiError || t('Falha ao revisar com IA.')}
        </div>
      )
    }
    if (file.aiStatus === 'idle' || (!file.aiOpinion && !file.aiSummary && !file.aiVerdict && findings.length === 0)) {
      return (
        <EmptyState
          icon={<Icon name="sparkles" size={18} />}
          title={t('Sem parecer de IA ainda.')}
          description={t('Escolha a lente e clique em Revisar com IA para analisar este arquivo.')}
          className="py-6"
        />
      )
    }

    return (
      <div className="space-y-4">
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant={verdictVariant(file.aiVerdict)} size="md">
            {file.aiVerdict || t('Sem veredito')}
          </Badge>
          {file.aiLens && (
            <Badge variant="outline">
              {t('lente:')} {lensLabel(file.aiLens)}
            </Badge>
          )}
          {file.aiStatus === 'done' && <Badge variant="success">{t('concluído')}</Badge>}
        </div>

        {file.aiSummary && (
          <section className="space-y-1">
            <h4 className="text-xs font-semibold uppercase tracking-wide text-fg-muted">
              {t('Resumo')}
            </h4>
            <p className="whitespace-pre-wrap break-words text-sm text-fg">{file.aiSummary}</p>
          </section>
        )}

        {file.aiOpinion && (
          <section className="space-y-1">
            <h4 className="text-xs font-semibold uppercase tracking-wide text-fg-muted">
              {t('Opinião da IA')}
            </h4>
            <p className="whitespace-pre-wrap break-words text-sm text-fg">{file.aiOpinion}</p>
          </section>
        )}

        <section className="space-y-2">
          <h4 className="text-xs font-semibold uppercase tracking-wide text-fg-muted">
            {t('Achados')} ({findings.length})
          </h4>
          {findings.length === 0 ? (
            <p className="text-sm text-fg-muted">{t('Nenhum achado apontado.')}</p>
          ) : (
            <div className="space-y-2">
              {findings.map((finding, index) => {
                const dismissed = !!finding.dismissed
                const busy = dismissBusy != null && dismissBusy === (finding.id ?? 'finding')
                return (
                  <div
                    key={finding.id ?? index}
                    className={clsx(
                      'rounded-md border border-border bg-surface-2 p-3',
                      dismissed && 'opacity-60',
                    )}
                  >
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge variant={findingVariant(finding.severity)}>
                        {finding.severity || 'LOW'}
                      </Badge>
                      {finding.line != null && (
                        <span className="font-mono text-xs text-fg-muted">
                          {t('linha')} {finding.line}
                        </span>
                      )}
                      {finding.lineValid === false && (
                        <span className="text-xs text-warning">
                          {t('linha não encontrada no diff')}
                        </span>
                      )}
                      {dismissed && <Badge variant="neutral">{t('descartado')}</Badge>}
                      <span className="min-w-0 flex-1" />
                      <Button
                        size="sm"
                        variant="ghost"
                        loading={busy}
                        disabled={dismissBusy != null}
                        onClick={() => toggleDismiss(finding)}
                      >
                        {dismissed ? t('Reativar') : t('Descartar')}
                      </Button>
                    </div>
                    {finding.title && (
                      <p className="mt-1.5 text-sm font-medium text-fg">{finding.title}</p>
                    )}
                    {finding.detail && (
                      <p className="mt-1 whitespace-pre-wrap break-words text-sm text-fg-muted">
                        {finding.detail}
                      </p>
                    )}
                    {finding.suggestion && (
                      <p className="mt-1.5 whitespace-pre-wrap break-words text-sm text-fg">
                        <span className="font-medium">{t('Sugestão:')}</span> {finding.suggestion}
                      </p>
                    )}
                  </div>
                )
              })}
            </div>
          )}
        </section>

        {suggestions.length > 0 && (
          <section className="space-y-1.5">
            <h4 className="text-xs font-semibold uppercase tracking-wide text-fg-muted">
              {t('Sugestões')}
            </h4>
            <ul className="list-disc space-y-1 pl-5 text-sm text-fg">
              {suggestions.map((suggestion, index) => (
                <li key={index} className="break-words">
                  {typeof suggestion === 'string' ? suggestion : JSON.stringify(suggestion)}
                </li>
              ))}
            </ul>
          </section>
        )}
      </div>
    )
  }

  return (
    <Card padding="md">
      <div className="flex flex-col gap-3">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="min-w-0">
            <h3 className="text-sm font-semibold text-fg">{t('Parecer e ações do arquivo')}</h3>
            <p className="truncate font-mono text-xs text-fg-muted" title={file.path}>
              {file.path}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Button
              size="sm"
              variant={file.reviewedByUser ? 'secondary' : 'primary'}
              loading={actionBusy === 'reviewed'}
              disabled={actionBusy !== ''}
              onClick={toggleReviewed}
            >
              {file.reviewedByUser ? t('Reabrir') : t('Marcar como revisado')}
            </Button>
            <Button
              size="sm"
              variant="secondary"
              loading={actionBusy === 'ignored'}
              disabled={actionBusy !== ''}
              onClick={toggleIgnored}
            >
              {file.ignored ? t('Reincluir') : t('Ignorar')}
            </Button>
          </div>
        </div>

        <div className="flex flex-wrap items-end gap-2">
          <Field label={t('Lente da IA')} className="w-full sm:w-48">
            <Select
              value={lens}
              onValueChange={setLens}
              options={lensOptions}
              ariaLabel={t('Lente da IA')}
            />
          </Field>
          <Button
            onClick={reviewWithAI}
            loading={aiBusy}
            disabled={aiBusy || file.ignored}
            title={file.ignored ? t('Reinclua o arquivo para revisar com IA.') : undefined}
          >
            {file.aiStatus === 'done' ? t('Regerar') : t('Revisar com IA')}
          </Button>
          {file.ignored && (
            <span className="text-xs text-fg-muted">
              {t('Reinclua o arquivo para revisar com IA.')}
            </span>
          )}
          {file.aiStatus === 'done' && (file.aiModel || file.aiGeneratedAt) && (
            <span className="text-xs text-fg-muted">
              {[file.aiModel, formatDateTime(file.aiGeneratedAt)].filter(Boolean).join(' · ')}
            </span>
          )}
        </div>

        {errorToShow && (
          <div
            role="alert"
            className="rounded-md border border-danger/30 bg-danger-soft px-3 py-2 text-sm text-danger"
          >
            {errorToShow}
          </div>
        )}

        <Tabs
          value={tab}
          onValueChange={setTab}
          ariaLabel={t('Painel do arquivo')}
          tabs={[
            { value: 'ai', label: t('Parecer IA') },
            { value: 'opinion', label: t('Opinião do revisor') },
            { value: 'questions', label: t('Perguntas') },
          ]}
        >
          {tab === 'ai' && renderAIPanel()}
          {tab === 'opinion' && (
            <div className="space-y-3">
              <Field
                label={t('Sua opinião sobre este arquivo')}
                hint={t('Fica registrada na revisão e entra no contexto do relatório.')}
              >
                <Textarea
                  rows={6}
                  value={userOpinion}
                  onChange={(e) => setUserOpinion(e.target.value)}
                  placeholder={t('O que você observou neste arquivo...')}
                  aria-label={t('Sua opinião sobre este arquivo')}
                />
              </Field>
              <Button loading={savingOpinion} disabled={savingOpinion} onClick={saveOpinion}>
                {t('Salvar opinião')}
              </Button>
            </div>
          )}
          {tab === 'questions' && (
            <QuestionsPanel
              projectId={projectId}
              sessionId={sessionId}
              files={session?.files || []}
              currentFile={file}
            />
          )}
        </Tabs>
      </div>
    </Card>
  )
}
