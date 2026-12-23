import clsx from 'clsx'
import { t, tf } from '../../i18n'
import Icon from '../Icon.jsx'
import { Badge, Button, Card } from '../../ui'
import { riskVariant, shortSha } from './utils.js'

const RISK_TONES = {
  danger: 'border-danger/30 bg-danger-soft text-danger',
  warning: 'border-warning/30 bg-warning-soft text-warning',
  info: 'border-info/30 bg-info-soft text-info',
  neutral: 'border-border bg-surface-2 text-fg-muted',
}

export default function SessionHeader({
  session,
  revising,
  generatingReport,
  savingFolder,
  attaching,
  exportUrl,
  onRevision,
  onGenerateReport,
  onSaveFolder,
  onAttach,
  onClose,
  linkedTaskLabel,
  linkedTodoLabel,
}) {
  const files = session.files || []
  const fileCount = session.fileCount ?? files.length
  const reviewedCount = session.reviewedCount ?? files.filter((f) => f.reviewedByUser).length
  const ignoredCount = session.ignoredCount ?? files.filter((f) => f.ignored).length
  const isWorktree = session.targetKind === 'worktree' || !session.headRef
  const targetLabel = isWorktree ? t('working tree') : session.headRef
  const risks = Array.isArray(session.risks) ? session.risks : []
  const delta = session.delta || null

  return (
    <Card padding="md">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="min-w-0 break-words text-lg font-semibold text-fg">
              <span className="font-mono">{session.baseRef || '?'}</span>
              {' → '}
              <span className="font-mono">{targetLabel}</span>
            </h2>
            <Badge variant="accent">{tf('Rodada {n}', { n: session.round ?? 1 })}</Badge>
            {session.compareMode && (
              <Badge variant="outline">
                {session.compareMode === 'two' ? t('ponta a ponta') : t('merge-base')}
              </Badge>
            )}
          </div>
          <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-fg-muted">
            {session.baseSha && (
              <span className="font-mono" title={session.baseSha}>
                {t('base')} {shortSha(session.baseSha)}
              </span>
            )}
            {session.headSha && (
              <span className="font-mono" title={session.headSha}>
                {t('alvo')} {shortSha(session.headSha)}
              </span>
            )}
            {session.mergeBaseSha && (
              <span className="font-mono" title={session.mergeBaseSha}>
                {t('merge-base')} {shortSha(session.mergeBaseSha)}
              </span>
            )}
            <span className="tabular-nums">
              {tf('{files} arquivos · {reviewed} revisados · {ignored} ignorados', {
                files: fileCount ?? 0,
                reviewed: reviewedCount ?? 0,
                ignored: ignoredCount ?? 0,
              })}
            </span>
            {session.parentSessionId != null && (
              <span>{tf('derivada da sessão #{n}', { n: session.parentSessionId })}</span>
            )}
          </div>
          {(linkedTaskLabel || linkedTodoLabel) && (
            <div className="mt-1 flex flex-wrap items-center gap-1.5 text-xs text-fg-muted">
              {linkedTaskLabel && <Badge variant="outline">{linkedTaskLabel}</Badge>}
              {linkedTodoLabel && <Badge variant="outline">{linkedTodoLabel}</Badge>}
            </div>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button variant="secondary" onClick={onRevision} loading={revising} disabled={revising}>
            {t('Atualizar revisão')}
          </Button>
          <Button variant="secondary" onClick={onGenerateReport} loading={generatingReport} disabled={generatingReport}>
            {t('Gerar relatório')}
          </Button>
          <Button
            as="a"
            variant="secondary"
            href={exportUrl}
            target="_blank"
            rel="noreferrer"
            download
          >
            {t('Exportar .md')}
          </Button>
          <Button variant="secondary" onClick={onSaveFolder} loading={savingFolder} disabled={savingFolder}>
            {t('Salvar na pasta')}
          </Button>
          <Button variant="secondary" onClick={onAttach} loading={attaching} disabled={attaching}>
            {t('Anexar ao card/TODO')}
          </Button>
          <Button
            variant="ghost"
            iconOnly
            aria-label={t('Fechar revisão')}
            title={t('Fechar revisão')}
            onClick={onClose}
          >
            <Icon name="close" size={16} />
          </Button>
        </div>
      </div>

      {delta && (
        <div
          role="status"
          className="mt-3 rounded-md border border-info/30 bg-info-soft px-3 py-2 text-sm text-info"
        >
          {tf('Revisão incremental da rodada {n}: {changed} alterados, {added} adicionados, {removed} removidos.', {
            n: delta.fromRound ?? '?',
            changed: (delta.changedPaths || []).length,
            added: (delta.addedPaths || []).length,
            removed: (delta.removedPaths || []).length,
          })}
        </div>
      )}

      {risks.length > 0 ? (
        <div className="mt-3 space-y-2">
          {risks.map((risk, index) => {
            const variant = riskVariant(risk.severity)
            const tone = RISK_TONES[variant] || RISK_TONES.neutral
            const paths = Array.isArray(risk.paths) ? risk.paths : []
            const titleAttr = [risk.code, risk.title, risk.detail, ...paths].filter(Boolean).join(' — ')
            return (
              <div
                key={`${risk.code || 'risk'}-${index}`}
                className={clsx('rounded-md border px-3 py-2 text-sm', tone)}
                title={titleAttr}
                role="note"
              >
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant={variant}>{String(risk.severity || 'info').toUpperCase()}</Badge>
                  {risk.code && <span className="font-mono text-xs opacity-80">{risk.code}</span>}
                  {risk.title && <span className="font-semibold">{risk.title}</span>}
                </div>
                {risk.detail && <p className="mt-1 text-xs opacity-90">{risk.detail}</p>}
                {paths.length > 0 && (
                  <p className="mt-1 truncate font-mono text-xs opacity-80" title={paths.join(', ')}>
                    {paths.join(', ')}
                  </p>
                )}
              </div>
            )
          })}
        </div>
      ) : (
        <p className="mt-3 text-xs text-fg-muted">{t('Nenhum risco detectado pelas regras.')}</p>
      )}
    </Card>
  )
}
