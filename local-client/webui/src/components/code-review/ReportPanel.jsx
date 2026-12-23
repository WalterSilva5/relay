import { useEffect, useState } from 'react'
import { t, tf } from '../../i18n'
import Icon from '../Icon.jsx'
import { Badge, Button, Card, CardHeader, EmptyState, Tabs, Textarea, useToast } from '../../ui'
import { errorMessage, formatDateTime } from './utils.js'

export default function ReportPanel({
  session,
  generating = false,
  savingField = null,
  savingFolder = false,
  exportUrl,
  onGenerate,
  onSaveField,
  onSaveFolder,
}) {
  const [tab, setTab] = useState('full')
  const [reportMd, setReportMd] = useState(session?.reportMd || '')
  const [shortMd, setShortMd] = useState(session?.shortSummaryMd || '')
  const toast = useToast()

  useEffect(() => {
    setReportMd(session?.reportMd || '')
  }, [session?.id, session?.reportMd])

  useEffect(() => {
    setShortMd(session?.shortSummaryMd || '')
  }, [session?.id, session?.shortSummaryMd])

  if (!session) return null

  const files = session.files || []
  const reviewed = files.filter((f) => f.reviewedByUser).length
  const ignored = files.filter((f) => f.ignored).length
  const pending = files.filter((f) => !f.reviewedByUser && !f.ignored).length
  const total = files.length
  const hasReport = Boolean(
    (session.reportMd || '').trim() || (session.shortSummaryMd || '').trim(),
  )
  const currentValue = tab === 'full' ? reportMd : shortMd
  const currentField = tab === 'full' ? 'reportMd' : 'shortSummaryMd'

  const coverage = (
    <div className="mt-3 flex flex-wrap items-center gap-2" aria-label={t('Cobertura de arquivos')}>
      <Badge variant="success">{tf('{n} revisados', { n: reviewed })}</Badge>
      <Badge variant="neutral">{tf('{n} ignorados', { n: ignored })}</Badge>
      <Badge variant="warning">{tf('{n} pendentes', { n: pending })}</Badge>
      <Badge variant="outline">{tf('{n} arquivos', { n: total })}</Badge>
    </div>
  )

  const copy = async () => {
    try {
      if (!navigator.clipboard?.writeText) {
        throw new Error(t('Área de transferência indisponível.'))
      }
      await navigator.clipboard.writeText(currentValue || '')
      toast({ title: t('Copiado!'), tone: 'success' })
    } catch (e) {
      toast({ title: errorMessage(e), tone: 'danger' })
    }
  }

  if (!hasReport) {
    return (
      <Card padding="md">
        <CardHeader
          title={t('Relatório da revisão')}
          description={t('Gere um relatório completo e um resumo curto a partir dos pareceres e opiniões.')}
        />
        {coverage}
        <EmptyState
          icon={<Icon name="clipboard" size={18} />}
          title={t('Nenhum relatório gerado ainda.')}
          description={t('Clique em Gerar relatório para consolidar a revisão.')}
          action={
            <Button onClick={onGenerate} loading={generating} disabled={generating}>
              {t('Gerar relatório')}
            </Button>
          }
          className="py-6"
        />
      </Card>
    )
  }

  return (
    <Card padding="md">
      <CardHeader
        title={t('Relatório da revisão')}
        description={t('Edite, copie ou exporte os relatórios gerados.')}
        action={
          <Button size="sm" variant="secondary" onClick={onGenerate} loading={generating} disabled={generating}>
            {t('Regerar relatório')}
          </Button>
        }
      />
      {coverage}
      {(session.reportGeneratedAt || session.reportModel) && (
        <p className="mt-2 text-xs text-fg-muted">
          {session.reportGeneratedAt && `${t('Gerado em')} ${formatDateTime(session.reportGeneratedAt)}`}
          {session.reportGeneratedAt && session.reportModel ? ' · ' : ''}
          {session.reportModel || ''}
        </p>
      )}

      <div className="mt-3">
        <Tabs
          value={tab}
          onValueChange={setTab}
          ariaLabel={t('Relatórios')}
          tabs={[
            { value: 'full', label: t('Relatório completo') },
            { value: 'short', label: t('Resumo curto') },
          ]}
        >
          <div className="space-y-3">
            <Textarea
              className="font-mono text-xs"
              rows={14}
              value={currentValue}
              onChange={(e) => {
                if (tab === 'full') setReportMd(e.target.value)
                else setShortMd(e.target.value)
              }}
              placeholder={tab === 'full' ? t('Relatório em markdown...') : t('Resumo curto em markdown...')}
              aria-label={tab === 'full' ? t('Relatório completo') : t('Resumo curto')}
            />
            <div className="flex flex-wrap items-center gap-2">
              <Button
                loading={savingField === currentField}
                disabled={savingField != null}
                onClick={() => onSaveField?.(currentField, currentValue)}
              >
                {t('Salvar alterações')}
              </Button>
              <Button variant="secondary" onClick={copy}>
                {t('Copiar')}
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
            </div>
          </div>
        </Tabs>
      </div>
    </Card>
  )
}
