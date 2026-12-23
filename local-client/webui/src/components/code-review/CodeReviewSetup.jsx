import { t } from '../../i18n'
import { Button, Card, CardHeader, Field, Input, SegmentedControl, Select } from '../../ui'
import { CODE_REVIEW_LENSES } from './utils.js'

export default function CodeReviewSetup({
  repoPath,
  onRepoPathChange,
  recentRepos,
  onLoadBranches,
  loadingBranches,
  erroBranches,
  branchesInfo,
  baseBranch,
  onBaseBranchChange,
  baseRefOverride,
  onBaseRefOverrideChange,
  targetKind,
  onTargetKindChange,
  headBranch,
  onHeadBranchChange,
  headRefOverride,
  onHeadRefOverrideChange,
  compareMode,
  onCompareModeChange,
  lens,
  onLensChange,
  taskOptions,
  linkedTaskId,
  onLinkedTaskIdChange,
  todoOptions,
  linkedTodoId,
  onLinkedTodoIdChange,
  onCreate,
  creating,
}) {
  const branches = branchesInfo?.branches || []
  const branchOptions = branches
    .filter((b) => b && b.name)
    .map((b) => ({
      value: b.name,
      label: b.isCurrent ? `${b.name} ${t('(atual)')}` : b.name,
    }))
  if (baseBranch && !branchOptions.some((o) => o.value === baseBranch)) {
    branchOptions.push({ value: baseBranch, label: baseBranch })
  }
  if (headBranch && !branchOptions.some((o) => o.value === headBranch)) {
    branchOptions.push({ value: headBranch, label: headBranch })
  }

  const effectiveBase = (baseRefOverride || '').trim() || baseBranch
  const effectiveHead = (headRefOverride || '').trim() || headBranch
  const canCreate = Boolean(
    repoPath.trim()
    && branchesInfo
    && effectiveBase
    && (targetKind === 'worktree' || effectiveHead),
  )

  const lensOptions = CODE_REVIEW_LENSES.map((o) => ({ value: o.value, label: t(o.label) }))
  const taskSelectOptions = [{ value: 'none', label: t('Nenhum') }, ...(taskOptions || [])]
  const todoSelectOptions = [{ value: 'none', label: t('Nenhum') }, ...(todoOptions || [])]

  return (
    <Card padding="md">
      <CardHeader
        title={t('Comparação da revisão')}
        description={t('Escolha o repositório, a base e o alvo do diff para iniciar a revisão assistida.')}
      />

      <div className="mt-3 flex flex-col gap-2 sm:flex-row sm:items-end">
        <div className="min-w-0 flex-1">
          <Field
            label={t('Caminho do repositório')}
            hint={t('Caminho absoluto do clone local do repositório.')}
          >
            <Input
              value={repoPath}
              onChange={(e) => onRepoPathChange(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && repoPath.trim() && !loadingBranches) {
                  e.preventDefault()
                  onLoadBranches()
                }
              }}
              placeholder="/home/..."
              aria-label={t('Caminho do repositório')}
            />
          </Field>
        </div>
        <Button
          variant="secondary"
          onClick={onLoadBranches}
          loading={loadingBranches}
          disabled={!repoPath.trim() || loadingBranches}
        >
          {t('Carregar branches')}
        </Button>
      </div>

      {recentRepos && recentRepos.length > 0 && (
        <div className="mt-3">
          <p className="text-xs font-medium text-fg-muted">{t('Repositórios recentes')}</p>
          <div className="mt-1.5 flex flex-wrap gap-1.5">
            {recentRepos.map((repo) => (
              <Button
                key={repo}
                type="button"
                variant="ghost"
                size="sm"
                className="max-w-full border border-border"
                title={repo}
                onClick={() => onRepoPathChange(repo)}
              >
                <span className="max-w-64 truncate">{repo}</span>
              </Button>
            ))}
          </div>
        </div>
      )}

      {erroBranches && (
        <div
          role="alert"
          className="mt-3 rounded-md border border-danger/30 bg-danger-soft px-3 py-2 text-sm text-danger"
        >
          {erroBranches}
        </div>
      )}

      {branchesInfo && (
        <div className="mt-4 space-y-4 border-t border-border pt-4">
          {branchesInfo.currentBranch && (
            <p className="text-xs text-fg-muted">
              {t('Branch atual:')}{' '}
              <span className="font-mono text-fg">{branchesInfo.currentBranch}</span>
            </p>
          )}

          <div className="grid gap-3 md:grid-cols-2">
            <Field label={t('Branch base')}>
              <Select
                value={baseBranch || branchOptions[0]?.value || 'none'}
                onValueChange={onBaseBranchChange}
                options={branchOptions.length ? branchOptions : [{ value: 'none', label: t('Sem branches') }]}
                disabled={branchOptions.length === 0}
                ariaLabel={t('Branch base')}
              />
            </Field>
            <Field
              label={t('Ou ref avançada (base)')}
              hint={t('Se preenchida, substitui a branch base selecionada.')}
            >
              <Input
                value={baseRefOverride}
                onChange={(e) => onBaseRefOverrideChange(e.target.value)}
                placeholder={t('ex.: origin/main, HEAD~1')}
                aria-label={t('Ou ref avançada (base)')}
              />
            </Field>
          </div>

          <div className="space-y-2">
            <span className="block text-sm font-medium text-fg">{t('Tipo de alvo')}</span>
            <SegmentedControl
              ariaLabel={t('Tipo de alvo')}
              value={targetKind}
              onChange={onTargetKindChange}
              options={[
                { value: 'branch', label: t('Branch') },
                { value: 'worktree', label: t('Working tree') },
              ]}
            />
          </div>

          {targetKind === 'branch' ? (
            <div className="grid gap-3 md:grid-cols-2">
              <Field label={t('Branch alvo')}>
                <Select
                  value={headBranch || branchOptions[0]?.value || 'none'}
                  onValueChange={onHeadBranchChange}
                  options={branchOptions.length ? branchOptions : [{ value: 'none', label: t('Sem branches') }]}
                  disabled={branchOptions.length === 0}
                  ariaLabel={t('Branch alvo')}
                />
              </Field>
              <Field
                label={t('Ou ref avançada (alvo)')}
                hint={t('Se preenchida, substitui a branch alvo selecionada.')}
              >
                <Input
                  value={headRefOverride}
                  onChange={(e) => onHeadRefOverrideChange(e.target.value)}
                  placeholder={t('ex.: origin/feature, HEAD')}
                  aria-label={t('Ou ref avançada (alvo)')}
                />
              </Field>
            </div>
          ) : (
            <p className="text-xs text-fg-muted">
              {t('Working tree compara as alterações locais ainda não commitadas com a base escolhida.')}
            </p>
          )}

          <div className="grid gap-3 md:grid-cols-2">
            <Field
              label={t('Modo de comparação')}
              hint={targetKind === 'worktree'
                ? t('Indisponível para working tree.')
                : t('merge-base compara a partir do ancestral comum; ponta a ponta compara as duas pontas.')}
            >
              <Select
                value={compareMode}
                onValueChange={onCompareModeChange}
                disabled={targetKind === 'worktree'}
                ariaLabel={t('Modo de comparação')}
                options={[
                  { value: 'three', label: t('merge-base (base...alvo)') },
                  { value: 'two', label: t('ponta a ponta (base..alvo)') },
                ]}
              />
            </Field>
            <Field label={t('Lente padrão (IA)')}>
              <Select
                value={lens}
                onValueChange={onLensChange}
                ariaLabel={t('Lente padrão (IA)')}
                options={lensOptions}
              />
            </Field>
          </div>

          <div className="grid gap-3 md:grid-cols-2">
            <Field label={t('Card do board (opcional)')}>
              <Select
                value={linkedTaskId || 'none'}
                onValueChange={onLinkedTaskIdChange}
                ariaLabel={t('Card do board (opcional)')}
                options={taskSelectOptions}
              />
            </Field>
            <Field label={t('TODO vinculado (opcional)')}>
              <Select
                value={linkedTodoId || 'none'}
                onValueChange={onLinkedTodoIdChange}
                ariaLabel={t('TODO vinculado (opcional)')}
                options={todoSelectOptions}
              />
            </Field>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Button onClick={onCreate} loading={creating} disabled={!canCreate || creating}>
              {t('Iniciar revisão')}
            </Button>
            {!canCreate && (
              <span className="text-xs text-fg-muted">
                {t('Preencha o repositório, a base e o alvo.')}
              </span>
            )}
          </div>
        </div>
      )}
    </Card>
  )
}
