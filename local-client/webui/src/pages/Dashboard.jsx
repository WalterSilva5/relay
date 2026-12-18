import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { getMetrics, getActivity, getProjects, getDigest, postBulletList, getDailyBriefings, runDailyStartup, getAiUsage } from '../api'
import { t, tf } from '../i18n'
import Icon from '../components/Icon.jsx'
import {
  Avatar, Badge, Button, Card, CardHeader, Dialog, EmptyState, Input, PageHeader, Progress, Select, Skeleton, StatCard, Textarea,
  useToast,
} from '../ui'

function fmtWhen(iso) {
  if (!iso) return ''
  const d = new Date(iso)
  return d.toLocaleString(undefined, { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' })
}

// Rótulo curto e legível para o log de atividade.
const ACTION_LABEL = {
  created: 'criada',
  moved: 'movida',
  archived: 'arquivada',
  unarchived: 'desarquivada',
  updated: 'atualizada',
  deleted: 'removida',
  commented: 'comentada',
  daily_imported: 'daily importado',
}

export default function Dashboard({ embedded = false } = {}) {
  const [metrics, setMetrics] = useState(null)
  const [activity, setActivity] = useState([])
  const [projects, setProjects] = useState([])
  const [error, setError] = useState('')
  const [digest, setDigest] = useState(null)
  const [digestLoading, setDigestLoading] = useState(false)
  const toast = useToast()

  // Bullet list de registro: modal com contexto manual, gera via API.
  const hojeISO = () => {
    const d = new Date()
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
  }
  const [bulletOpen, setBulletOpen] = useState(false)
  const [bulletDate, setBulletDate] = useState(hojeISO)
  const [bulletProject, setBulletProject] = useState('')
  const [bulletInputs, setBulletInputs] = useState({ foco: '', time: '', travas: '', proximos: '' })
  const [bulletResult, setBulletResult] = useState(null)
  const [bulletLoading, setBulletLoading] = useState(false)
  const setBulletInput = (k, v) => setBulletInputs((atual) => ({ ...atual, [k]: v }))
  const gerarBullet = () => {
    setBulletLoading(true)
    postBulletList({
      projectId: bulletProject ? Number(bulletProject) : null,
      date: bulletDate || hojeISO(),
      inputs: bulletInputs,
    })
      .then(setBulletResult)
      .catch((e) => {
        setBulletResult(null)
        setError(String(e.response?.data?.detail || e.message || e))
      })
      .finally(() => setBulletLoading(false))
  }
  const copiarBullet = async () => {
    if (!bulletResult?.groups) return
    const texto = Object.entries(bulletResult.groups)
      .map(([tema, linhas]) => (Object.keys(bulletResult.groups).length > 1 ? `**${tema}**\n` : '') + linhas.map((l) => `- ${l}`).join('\n'))
      .join('\n\n')
    try {
      await navigator.clipboard.writeText(texto)
      toast?.({ title: t('Bullet list copiada.'), tone: 'success' })
    } catch {
      toast?.({ title: t('Falha ao copiar.'), tone: 'danger' })
    }
  }
  const [loading, setLoading] = useState(true)
  // Relatórios automáticos do dia (resumo de ontem por projeto)
  const [briefings, setBriefings] = useState([])
  const [briefLoading, setBriefLoading] = useState(false)
  const [uso, setUso] = useState(null)
  const carregarBriefings = () =>
    getDailyBriefings()
      .then((d) => setBriefings(d.items || []))
      .catch(() => {})
  const gerarRelatorios = () => {
    setBriefLoading(true)
    runDailyStartup(true)
      .then(() => {
        toast?.({ title: t('Gerando os relatórios do dia…'), tone: 'info' })
        setTimeout(carregarBriefings, 4000)
      })
      .catch((e) => setError(String(e.response?.data?.detail || e.message || e)))
      .finally(() => setTimeout(() => setBriefLoading(false), 4000))
  }
  const nav = useNavigate()

  const runDigest = () => {
    setDigestLoading(true)
    getDigest(1)
      .then(setDigest)
      .catch((e) => setError(e.response?.data?.detail || String(e.message || e)))
      .finally(() => setDigestLoading(false))
  }

  useEffect(() => {
    Promise.all([getMetrics(), getActivity(15), getProjects()])
      .then(([m, a, p]) => {
        setMetrics(m)
        setActivity(a)
        setProjects(p)
      })
      .catch((e) => setError(String(e.message || e)))
      .finally(() => setLoading(false))
    carregarBriefings()
    getAiUsage(7).then(setUso).catch(() => {})
  }, [])

  const s = metrics?.summary || {}
  const total = s.totalTasks || 0
  const entregues = s.deliveredTasks ?? s.doneTasks ?? 0
  const pct = s.deliveredPct ?? (total ? Math.round((entregues / total) * 100) : 0)
  const cards = [
    { lbl: t('Tarefas'), val: total, ico: 'clipboard', tone: 'accent' },
    { lbl: t('Em teste'), val: entregues, ico: 'check', tone: 'success', delta: { value: `${pct}%`, tone: 'success' } },
    { lbl: t('Lead time (h)'), val: s.avgLeadTimeHours != null ? Math.round(s.avgLeadTimeHours) : '—', ico: 'activity', tone: 'accent' },
    { lbl: t('Cycle time (h)'), val: s.avgCycleTimeHours != null ? Math.round(s.avgCycleTimeHours) : '—', ico: 'activity', tone: 'accent' },
  ]

  return (
    <div className="space-y-6">
      {!embedded && (
        <PageHeader
          title={t('Dashboard')}
          description={t('Visão geral do workspace ativo (via API).')}
        />
      )}

      {error && (
        <div role="alert" className="rounded-md border border-danger/30 bg-danger-soft px-3 py-2 text-sm text-danger">
          {error}
        </div>
      )}

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {cards.map((c) => (
          <StatCard
            key={c.lbl}
            label={c.lbl}
            value={loading ? <Skeleton w="w-16" h="h-8" /> : c.val}
            icon={<Icon name={c.ico} size={18} />}
            tone={c.tone}
            delta={loading ? null : c.delta}
          />
        ))}
      </div>

      <Card>
        <CardHeader
          title={t('Digest (standup)')}
          description={t('Gere um resumo "feito/fazendo/bloqueios" do seu trabalho recente.')}
          action={(
            <Button variant="secondary" onClick={runDigest} loading={digestLoading} disabled={digestLoading}>
              {digestLoading ? t('Gerando...') : t('Gerar com IA')}
            </Button>
          )}
        />

        {digest && (
          <div className="mt-4 space-y-3 text-sm text-fg">
            {digest.summary && <p>{digest.summary}</p>}
            {[
              ['done', t('Feito'), 'success'],
              ['doing', t('Fazendo'), 'accent'],
              ['blockers', t('Bloqueios'), 'danger'],
            ].map(([campo, rotulo, cor]) => (
              digest[campo]?.length > 0 && (
                <div key={campo} className="space-y-1.5">
                  <Badge variant={cor}>{rotulo}</Badge>
                  <ul className="list-disc space-y-1 pl-5">
                    {digest[campo].map((x, i) => <li key={i}>{x}</li>)}
                  </ul>
                </div>
              )
            ))}
          </div>
        )}
      </Card>

      <Card>
        <CardHeader
          title={t('Bullet list de registro')}
          description={t('Lista do dia no padrão de registro (particípio, agrupada). Preencha o contexto e gere.')}
          action={(
            <Button variant="secondary" onClick={() => { setBulletResult(null); setBulletOpen(true) }}>
              {t('Gerar bullet list')}
            </Button>
          )}
        />
      </Card>

      <Card>
        <CardHeader
          title={t('Relatórios do dia')}
          description={t('Resumo de ontem por projeto — gerado automaticamente na primeira abertura do dia.')}
          action={(
            <Button variant="secondary" onClick={gerarRelatorios} loading={briefLoading} disabled={briefLoading}>
              {t('Gerar agora')}
            </Button>
          )}
        />
        {briefings.length === 0 ? (
          <p className="mt-3 text-sm text-fg-muted">
            {t('Ainda não há resumo de ontem neste workspace. Use “Gerar agora” para produzir.')}
          </p>
        ) : (
          <div className="mt-3 space-y-3">
            {briefings.map((b) => (
              <div key={b.id} className="rounded-md border border-border bg-surface-2 px-3 py-2">
                <p className="text-xs font-semibold uppercase tracking-wide text-fg-muted">
                  {b.projectKey}{b.projectName ? ` — ${b.projectName}` : ''}
                </p>
                <p className="mt-1 whitespace-pre-wrap text-sm text-fg">{b.summary}</p>
              </div>
            ))}
          </div>
        )}
      </Card>

      {uso && (
        <Card>
          <CardHeader
            title={t('Uso de IA hoje')}
            description={t('Tokens por hora neste workspace — cadência e custo do dia.')}
            action={<Badge variant={uso.budget?.over ? 'danger' : uso.budget?.warn ? 'warning' : 'accent'}>{tf('{n} tokens', { n: uso.today ?? 0 })}</Badge>}
          />
          {uso.budget?.limit > 0 && (
            <Progress
              value={Math.min(100, uso.budget.pct || 0)}
              tone={uso.budget.over ? 'danger' : uso.budget.warn ? 'warning' : 'accent'}
              className="mt-3"
              label={t('Teto diário')}
            />
          )}
          <div className="mt-3 flex h-14 items-end gap-0.5" aria-hidden="true">
            {(uso.hours || []).map((v, h) => (
              <div
                key={h}
                title={`${String(h).padStart(2, '0')}h: ${v} tokens`}
                className={`flex-1 rounded-sm ${v ? 'bg-accent' : 'bg-surface-2'}`}
                style={{ height: `${v ? Math.max(6, Math.round((v / Math.max(1, ...uso.hours)) * 100)) : 4}%` }}
              />
            ))}
          </div>
          <p className="mt-1 text-xs text-fg-muted">
            {(uso.features || []).slice(0, 4).map((f) => `${f.feature} ${f.total}`).join(' · ') || t('Sem uso registrado ainda.')}
          </p>
        </Card>
      )}

      <Dialog open={bulletOpen} onOpenChange={setBulletOpen} title={t('Bullet list do dia')} size="lg">
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="flex flex-col gap-1 text-sm">
            <span className="text-xs font-semibold uppercase tracking-wide text-fg-muted">{t('Data')}</span>
            <Input type="date" value={bulletDate} onChange={(e) => setBulletDate(e.target.value)} />
          </label>
          <label className="flex flex-col gap-1 text-sm">
            <span className="text-xs font-semibold uppercase tracking-wide text-fg-muted">{t('Projeto')}</span>
            <Select
              value={bulletProject}
              onValueChange={setBulletProject}
              options={[
                { value: '', label: t('Workspace inteiro (geral)') },
                ...projects.map((p) => ({ value: String(p.id), label: p.key ? `${p.key} — ${p.name}` : p.name })),
              ]}
            />
          </label>
        </div>
        <div className="grid gap-3">
          {[
            ['foco', t('Foco do dia / o que foi feito'), t('Ex.: fechar o caixa, revisar PRs da fulana…')],
            ['time', t('Desempenho do time e comentários (vai para a análise semanal)'), t('Ex.: Moises travado no DBA; Ana entregou o caixa…')],
            ['travas', t('Travas e dependências'), t('Ex.: aguardando tabela X em homolog…')],
            ['proximos', t('Próximos passos'), t('Ex.: testar amanhã cedo…')],
          ].map(([k, rotulo, ph]) => (
            <label key={k} className="flex flex-col gap-1 text-sm">
              <span className="text-xs font-semibold uppercase tracking-wide text-fg-muted">{rotulo}</span>
              <Textarea rows={2} value={bulletInputs[k]} onChange={(e) => setBulletInput(k, e.target.value)} placeholder={ph} className="text-sm" />
            </label>
          ))}
        </div>
        {!bulletProject && bulletInputs.time.trim() && (
          <p className="text-xs text-warning">{t('Selecione um projeto para registrar o desempenho do time na análise semanal.')}</p>
        )}
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="secondary" onClick={gerarBullet} loading={bulletLoading} disabled={bulletLoading}>
            {bulletLoading ? t('Gerando…') : t('Gerar')}
          </Button>
          {bulletResult && Object.keys(bulletResult.groups || {}).length > 0 && (
            <Button variant="ghost" onClick={copiarBullet}>{t('Copiar')}</Button>
          )}
          {bulletResult?.engine === 'heuristic' && <span className="text-xs text-fg-muted">{t('resumo automático')}</span>}
          {bulletResult?.teamNoteSaved && <span className="text-xs text-fg-muted">{t('Desempenho registrado na análise semanal.')}</span>}
        </div>
        {bulletResult && Object.keys(bulletResult.groups || {}).length === 0 && !bulletLoading && (
          <p className="text-sm text-fg-muted">{t('Sem movimento no dia para listar. Preencha o contexto manual e gere de novo.')}</p>
        )}
        {bulletResult && Object.entries(bulletResult.groups || {}).map(([tema, linhas]) => (
          <div key={tema} className="space-y-1 text-sm">
            {Object.keys(bulletResult.groups).length > 1 && <p className="font-bold">{tema}</p>}
            <ul className="list-disc space-y-1 pl-5">
              {linhas.map((l, i) => <li key={i}>{l}</li>)}
            </ul>
          </div>
        ))}
      </Dialog>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader title={t('Atividade recente')} />

          {loading ? (
            <div className="mt-4 space-y-3">
              {[0, 1, 2, 3].map((i) => <Skeleton key={i} h="h-10" />)}
            </div>
          ) : activity.length === 0 ? (
            <EmptyState icon={<Icon name="activity" size={20} />} title={t('Nenhuma atividade.')} />
          ) : (
            <ul className="mt-2 divide-y divide-border">
              {activity.map((a) => (
                <li key={a.id} className="flex items-start gap-3 py-3">
                  <Avatar name={a.entityType} size="sm" />
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge>{ACTION_LABEL[a.action] || a.action}</Badge>
                      <span className="text-xs tabular-nums text-fg-muted">{fmtWhen(a.createdAt)}</span>
                    </div>
                    {a.detail ? <p className="mt-1 text-sm text-fg-muted">{a.detail}</p> : null}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card>
          <CardHeader title={t('Projetos')} />

          {loading ? (
            <div className="mt-4 space-y-2">
              {[0, 1, 2].map((i) => <Skeleton key={i} h="h-9" />)}
            </div>
          ) : projects.length === 0 ? (
            <EmptyState icon={<Icon name="folder" size={20} />} title={t('Nenhum projeto.')} />
          ) : (
            <div className="mt-3 space-y-1">
              {projects.map((p) => (
                <Button
                  key={p.id}
                  variant="ghost"
                  size="sm"
                  className="w-full"
                  onClick={() => nav(`/board/${p.id}`)}
                >
                  <Badge variant="accent" className="shrink-0">{p.key}</Badge>
                  <span className="min-w-0 flex-1 truncate text-left">{p.name}</span>
                  <Icon name="chevronLeft" size={14} className="shrink-0 rotate-180 text-fg-subtle" />
                </Button>
              ))}
            </div>
          )}
        </Card>
      </div>
    </div>
  )
}
