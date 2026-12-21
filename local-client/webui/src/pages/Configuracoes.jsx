import { useEffect, useState } from 'react'
import {
  getCoachConfig, getSettings, putCoachConfig, updateSettings,
  createBackup, listBackups, backupDownloadUrl,
  testAiConnection, listAiModels, verifyAiModel,
  getAiUsage, getDailyRoutine, saveDailyRoutine, runDailyRoutine,
  getRemindersSettings, saveRemindersSettings,
} from '../api'
import { getTheme, applyTheme, getEffectiveTheme, getAutoConfig, setAutoConfig, syncAutoTheme } from '../theme'
import { t, tf } from '../i18n'
import Icon from '../components/Icon'
import SyncCard from '../components/SyncCard.jsx'
import {
  Badge, Button, Card, CardHeader, Checkbox, Dialog, Field, Input, PageHeader,
  Progress, SectionTitle, SegmentedControl, Select, Skeleton, Switch, useToast,
} from '../ui'

export default function Configuracoes() {
  const [settings, setSettings] = useState(null)
  const [error, setError] = useState('')
  const [selectedProviderId, setSelectedProviderId] = useState('')
  const [coach, setCoach] = useState(null)
  // testes de provedor de IA (mesma checagem do desktop)
  const [testando, setTestando] = useState(false)
  const [listando, setListando] = useState(false)
  const [verificando, setVerificando] = useState(false)
  const [modelos, setModelos] = useState([])
  const [modelosOpen, setModelosOpen] = useState(false)
  const [modeloEscolhido, setModeloEscolhido] = useState('')
  // aparência
  const [tema, setTema] = useState(getTheme())
  const [temaEfetivo, setTemaEfetivo] = useState(() => getEffectiveTheme())
  const [autoCfg, setAutoCfgState] = useState(() => getAutoConfig())
  // Rotina agendada (relatórios/PDF) e uso de IA
  const [rotina, setRotina] = useState(null)
  const [uso, setUso] = useState(null)
  const [salvandoRotina, setSalvandoRotina] = useState(false)
  const [rodandoAcao, setRodandoAcao] = useState('')
  // Lembretes por horário (focados nos TODOs)
  const [lembretes, setLembretes] = useState(null)
  const [salvandoLembretes, setSalvandoLembretes] = useState(false)

  useEffect(() => {
    // Acompanha trocas do SO quando a preferência é "sistema".
    try {
      const mq = window.matchMedia('(prefers-color-scheme: light)')
      const onChange = () => setTemaEfetivo(getEffectiveTheme())
      if (typeof mq.addEventListener === 'function') mq.addEventListener('change', onChange)
      else if (typeof mq.addListener === 'function') mq.addListener(onChange)
      return () => {
        if (typeof mq.removeEventListener === 'function') mq.removeEventListener('change', onChange)
        else if (typeof mq.removeListener === 'function') mq.removeListener(onChange)
      }
    } catch {
      return undefined
    }
  }, [])

  // Mantém a tela sincronizada quando o tema muda em outro lugar (ex.: Topbar).
  useEffect(() => {
    const sync = () => {
      setTema(getTheme())
      setTemaEfetivo(getEffectiveTheme())
      setAutoCfgState(getAutoConfig())
    }
    const onCustom = (e) => {
      if (e?.detail) {
        setTema(e.detail)
        setTemaEfetivo(getEffectiveTheme())
      } else sync()
    }
    const onAuto = (e) => {
      if (e?.detail) setAutoCfgState(e.detail)
      else setAutoCfgState(getAutoConfig())
    }
    window.addEventListener('storage', sync)
    window.addEventListener('relay-theme-change', onCustom)
    window.addEventListener('relay-theme-auto-change', onAuto)
    return () => {
      window.removeEventListener('storage', sync)
      window.removeEventListener('relay-theme-change', onCustom)
      window.removeEventListener('relay-theme-auto-change', onAuto)
    }
  }, [])

  const trocarTema = (valor) => {
    setTema(applyTheme(valor))
    setTemaEfetivo(getEffectiveTheme())
    // Ao escolher automático, aplica já o período atual.
    if (valor === 'auto') setTimeout(() => {
      syncAutoTheme({ force: true })
      setTemaEfetivo(getEffectiveTheme())
    }, 0)
  }

  const mudarAuto = (patch) => {
    const novo = setAutoConfig({ ...autoCfg, ...patch })
    setAutoCfgState(novo)
    syncAutoTheme({ force: true })
    setTemaEfetivo(getEffectiveTheme())
  }

  const carregarUso = () => getAiUsage(7).then(setUso).catch(() => {})

  useEffect(() => {
    getDailyRoutine().then(setRotina).catch(() => {})
    getRemindersSettings().then(setLembretes).catch(() => {})
    carregarUso()
  }, [])

  const mudarLembrete = (indice, patch) =>
    setLembretes((atual) => atual ? {
      ...atual,
      items: (atual.items || []).map((it, i) => (i === indice ? { ...it, ...patch } : it)),
    } : atual)

  const adicionarLembrete = () =>
    setLembretes((atual) => {
      const items = atual?.items || []
      const proximaHora = ['12:00', '17:00', '09:00'].find((h) => !items.some((i) => i.time === h)) || '10:00'
      return {
        ...(atual || { enabled: true }),
        items: [...items, {
          id: '', time: proximaHora, title: t('Novo lembrete'),
          message: t('Revisar os TODOs do dia.'), enabled: true,
        }],
      }
    })

  const removerLembrete = (indice) =>
    setLembretes((atual) => atual ? {
      ...atual,
      items: (atual.items || []).filter((_, i) => i !== indice),
    } : atual)

  const salvarLembretes = async () => {
    if (!lembretes) return
    setSalvandoLembretes(true)
    try {
      const d = await saveRemindersSettings(lembretes)
      setLembretes(d)
      toast?.({ title: t('Lembretes salvos.'), tone: 'success' })
    } catch (e) {
      setError(String(e.response?.data?.detail || e.message || e))
    } finally {
      setSalvandoLembretes(false)
    }
  }

  const mudarRotina = (patch) => setRotina((atual) => atual ? {
    ...atual,
    config: { ...atual.config, ...(patch.config || {}) },
    budget: { ...atual.budget, ...(patch.budget || {}) },
  } : atual)

  const salvarRotina = async () => {
    if (!rotina) return
    setSalvandoRotina(true)
    try {
      const d = await saveDailyRoutine({
        enabled: rotina.config.enabled,
        reports: rotina.config.reports,
        pdf: rotina.config.pdf,
        dailyTokens: Number(rotina.budget?.dailyTokens || 0),
      })
      setRotina(d)
      carregarUso()
      toast?.({ title: t('Rotina salva.'), tone: 'success' })
    } catch (e) {
      setError(String(e.response?.data?.detail || e.message || e))
    } finally {
      setSalvandoRotina(false)
    }
  }

  const rodarAgora = async (action) => {
    if (rodandoAcao) return
    setRodandoAcao(action)
    try {
      await runDailyRoutine(action)
      toast?.({ title: action === 'pdf' ? t('PDFs gerados na home.') : t('Relatórios gerados.'), tone: 'success' })
      const d = await getDailyRoutine()
      setRotina(d)
      carregarUso()
    } catch (e) {
      setError(String(e.response?.data?.detail || e.message || e))
    } finally {
      setRodandoAcao('')
    }
  }
  // backup do banco (quem copia é a API; a tela só dispara e mostra)
  const [backupando, setBackupando] = useState(false)
  const [backups, setBackups] = useState([])
  const [backupDir, setBackupDir] = useState('')
  const [ultimoBackup, setUltimoBackup] = useState(null)
  // resultado dos testes de conexão/modelo (modal, como no desktop)
  const [resultado, setResultado] = useState(null)
  const toast = useToast()

  useEffect(() => {
    getSettings()
      .then((s) => {
        setSettings(s)
        setSelectedProviderId(s.activeProviderId)
      })
      .catch((e) => setError(e?.message || t('Erro ao carregar configurações')))
    getCoachConfig()
      .then(setCoach)
      .catch(() => setCoach({ enabled: true, interval_min: 90 }))
    carregarBackups()
  }, [])

  useEffect(() => {
    if (!resultado?.ok) return
    const timer = setTimeout(() => setResultado(null), 2500)
    return () => clearTimeout(timer)
  }, [resultado])

  const carregarBackups = async () => {
    try {
      const d = await listBackups()
      setBackups(d.backups || [])
      setBackupDir(d.dir || '')
    } catch {
      /* sem backup ainda é normal */
    }
  }

  const flash = (msg) => toast?.({ title: msg, tone: 'success' })

  const fazerBackup = async () => {
    setBackupando(true)
    setError('')
    try {
      const d = await createBackup()
      setUltimoBackup(d.backups?.[0] || null)
      await carregarBackups()
      flash(t('Backup concluído'))
    } catch (e) {
      const detalhe = e?.response?.data?.detail
      setError(typeof detalhe === 'string' ? detalhe : (e?.message || t('Falha no backup')))
    } finally {
      setBackupando(false)
    }
  }

  const tamanho = (bytes) => {
    const kb = (bytes || 0) / 1024
    return kb > 1024 ? `${(kb / 1024).toFixed(2)} MB` : `${Math.round(kb)} KB`
  }

  const saveCoach = async (patch) => {
    try {
      const updated = await putCoachConfig({ ...coach, ...patch })
      setCoach(updated)
      flash(t('Configuração salva'))
    } catch (e) {
      setError(e?.message || t('Erro ao salvar configurações'))
    }
  }

  // — Provedores de IA: testar / listar modelos / verificar modelo (paridade desktop) —
  const _corpoTeste = () => ({ providerId: selectedProviderId })
  const _informe = (ok, msg) => setResultado({ ok, msg })

  const onTestConnection = async () => {
    setTestando(true)
    try {
      const r = await testAiConnection(_corpoTeste())
      _informe(r.ok, r.message)
    } catch (e) {
      _informe(false, e?.response?.data?.detail || e?.message || String(e))
    } finally {
      setTestando(false)
    }
  }

  const onListModels = async () => {
    setListando(true)
    try {
      const r = await listAiModels(_corpoTeste())
      if (r.ok && r.models?.length) {
        setModelos(r.models)
        setModeloEscolhido(r.models[0])
        setModelosOpen(true)
      } else if (r.ok) {
        _informe(false, t('Conectado, mas nenhum modelo retornado.'))
      } else {
        _informe(false, r.message)
      }
    } catch (e) {
      _informe(false, e?.response?.data?.detail || e?.message || String(e))
    } finally {
      setListando(false)
    }
  }

  const usarModelo = async () => {
    if (!modeloEscolhido) return
    setModelosOpen(false)
    editProvider(selectedProviderId, 'model', modeloEscolhido)
    try {
      const vr = await verifyAiModel({ providerId: selectedProviderId, model: modeloEscolhido })
      _informe(vr.ok, vr.message)
    } catch (e) {
      _informe(false, e?.response?.data?.detail || e?.message || String(e))
    }
  }

  const onVerifyModel = async () => {
    setVerificando(true)
    try {
      const r = await verifyAiModel(_corpoTeste())
      _informe(r.ok, r.message)
    } catch (e) {
      _informe(false, e?.response?.data?.detail || e?.message || String(e))
    } finally {
      setVerificando(false)
    }
  }

  const apply = async (patch, okMsg) => {
    setError('')
    try {
      const updated = await updateSettings(patch)
      setSettings(updated)
      if (updated.activeProviderId != null) setSelectedProviderId(updated.activeProviderId)
      if (okMsg) flash(okMsg)
    } catch (e) {
      setError(e?.message || t('Erro ao salvar configurações'))
    }
  }

  const editProvider = (id, field, value) => {
    setSettings((prev) => ({
      ...prev,
      aiProviders: prev.aiProviders.map((p) => (p.id === id ? { ...p, [field]: value } : p)),
    }))
  }

  if (!settings) {
    return (
      <div className="space-y-6">
        <PageHeader
          title={t('Configurações')}
          description={t('Idioma, provedores de IA e transcrições')}
        />
        {error ? (
          <div className="rounded-md border border-danger bg-danger-soft p-3 text-sm text-danger">
            {error}
          </div>
        ) : (
          <Card>
            <div className="space-y-3">
              <Skeleton w="w-40" h="h-5" />
              <Skeleton h="h-9" />
              <Skeleton w="w-2/3" h="h-9" />
            </div>
          </Card>
        )}
      </div>
    )
  }

  const current = settings.aiProviders.find((p) => p.id === selectedProviderId) || settings.aiProviders[0]
  const maxHora = Math.max(1, ...((uso && uso.hours) || [0]))

  return (
    <div className="space-y-6">
      <PageHeader
        title={t('Configurações')}
        description={t('Idioma, provedores de IA e transcrições')}
      />

      {error && (
        <div className="rounded-md border border-danger bg-danger-soft p-3 text-sm text-danger">
          {error}
        </div>
      )}

      <Card>
        <CardHeader title={t('Aparência')} description={t('Tema atual:')} />
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <Badge variant="accent" size="md">
            {tema === 'dark' ? t('Escuro')
              : tema === 'light' ? t('Claro')
                : tema === 'system' ? t('Sistema') : t('Automático')}
            {(tema === 'system' || tema === 'auto') ? ` · ${temaEfetivo === 'light' ? t('claro agora') : t('escuro agora')}` : ''}
          </Badge>
          <SegmentedControl
            options={[
              { value: 'light', label: t('Claro') },
              { value: 'dark', label: t('Escuro') },
              { value: 'system', label: t('Sistema') },
              { value: 'auto', label: t('Automático') },
            ]}
            value={tema}
            onChange={trocarTema}
            ariaLabel={t('Tema da interface')}
          />
        </div>
        {tema === 'auto' && (
          <div className="mt-3 flex flex-wrap items-end gap-3">
            <Field label={t('Escurecer a partir de')}>
              <Input
                type="time"
                value={autoCfg.darkStart}
                onChange={(e) => mudarAuto({ darkStart: e.target.value })}
              />
            </Field>
            <Field label={t('Clarear a partir de')}>
              <Input
                type="time"
                value={autoCfg.lightStart}
                onChange={(e) => mudarAuto({ lightStart: e.target.value })}
              />
            </Field>
          </div>
        )}
        <p className="mt-2 text-xs text-fg-muted">
          {tema === 'auto'
            ? t('Automático alterna pelo horário; o botão do topo continua trocando na hora (o próximo horário reaplica o automático).')
            : t('Sistema segue o tema do computador automaticamente.')}
        </p>
      </Card>

      <Card>
        <CardHeader
          title={t('Rotina do dia')}
          description={t('Gera os relatórios e o PDF de métricas automaticamente nos horários abaixo (o app precisa estar aberto).')}
        />
        {!rotina ? (
          <Skeleton w="w-2/3" h="h-9" />
        ) : (
          <div className="mt-3 space-y-3">
            <Switch
              label={t('Rotina ativa')}
              checked={!!rotina.config.enabled}
              onCheckedChange={(v) => mudarRotina({ config: { enabled: v } })}
            />
            <div className="flex flex-wrap items-end gap-3">
              <Field label={t('Relatórios (resumo de ontem + acompanhamento)')}>
                <Input
                  type="time"
                  value={rotina.config.reports}
                  onChange={(e) => mudarRotina({ config: { reports: e.target.value } })}
                />
              </Field>
              <Field label={t('PDF de métricas')}>
                <Input
                  type="time"
                  value={rotina.config.pdf}
                  onChange={(e) => mudarRotina({ config: { pdf: e.target.value } })}
                />
              </Field>
              <Field label={t('Teto diário de tokens (0 = sem teto)')}>
                <Input
                  type="number"
                  min="0"
                  step="1000"
                  value={rotina.budget?.dailyTokens ?? 0}
                  onChange={(e) => mudarRotina({ budget: { dailyTokens: Number(e.target.value) } })}
                />
              </Field>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Button onClick={salvarRotina} loading={salvandoRotina} disabled={salvandoRotina}>
                {t('Salvar rotina')}
              </Button>
              <Button
                variant="secondary"
                onClick={() => rodarAgora('reports')}
                loading={rodandoAcao === 'reports'}
                disabled={!!rodandoAcao}
              >
                {t('Gerar relatórios agora')}
              </Button>
              <Button
                variant="secondary"
                onClick={() => rodarAgora('pdf')}
                loading={rodandoAcao === 'pdf'}
                disabled={!!rodandoAcao}
              >
                {t('Gerar PDF agora')}
              </Button>
            </div>
            <p className="text-xs text-fg-muted">
              {rotina.done?.reports
                ? tf('Relatórios já gerados hoje às {hora}.', { hora: (rotina.done.reports || '').slice(11, 16) })
                : t('Relatórios ainda não gerados hoje.')}
              {' '}
              {rotina.done?.pdf
                ? tf('PDF gerado hoje às {hora}.', { hora: (rotina.done.pdf || '').slice(11, 16) })
                : t('PDF ainda não gerado hoje.')}
            </p>
          </div>
        )}
      </Card>

      <Card>
        <CardHeader
          title={t('Lembretes por horário')}
          description={t('Avisa nos horários definidos, com o resumo dos TODOs abertos. Ex.: almoço, finalização do dia.')}
        />
        {!lembretes ? (
          <Skeleton w="w-2/3" h="h-9" />
        ) : (
          <div className="mt-3 space-y-3">
            <Switch
              label={t('Lembretes por horário ativos')}
              checked={lembretes.enabled !== false}
              onCheckedChange={(v) => setLembretes({ ...lembretes, enabled: v })}
            />
            <div className="space-y-2">
              {(lembretes.items || []).map((item, i) => (
                <div key={i} className="flex flex-wrap items-end gap-2 rounded-md border border-border p-2">
                  <div className="w-28">
                    <Field label={t('Horário')}>
                      <Input
                        type="time"
                        value={item.time}
                        onChange={(e) => mudarLembrete(i, { time: e.target.value })}
                      />
                    </Field>
                  </div>
                  <div className="w-44">
                    <Field label={t('Título')}>
                      <Input
                        value={item.title}
                        onChange={(e) => mudarLembrete(i, { title: e.target.value })}
                      />
                    </Field>
                  </div>
                  <div className="min-w-56 flex-1">
                    <Field label={t('Mensagem')}>
                      <Input
                        value={item.message}
                        onChange={(e) => mudarLembrete(i, { message: e.target.value })}
                      />
                    </Field>
                  </div>
                  <div className="pb-1.5">
                    <Checkbox
                      label={t('Ativo')}
                      checked={item.enabled !== false}
                      onCheckedChange={(v) => mudarLembrete(i, { enabled: !!v })}
                    />
                  </div>
                  <Button variant="ghost" size="sm" onClick={() => removerLembrete(i)}>
                    {t('Remover')}
                  </Button>
                </div>
              ))}
              {(lembretes.items || []).length === 0 && (
                <p className="text-sm text-fg-muted">{t('Nenhum lembrete por horário configurado.')}</p>
              )}
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Button onClick={salvarLembretes} loading={salvandoLembretes} disabled={salvandoLembretes}>
                {t('Salvar lembretes')}
              </Button>
              <Button variant="secondary" onClick={adicionarLembrete}>
                {t('Adicionar lembrete')}
              </Button>
            </div>
          </div>
        )}
      </Card>

      <SyncCard />

      <Card>
        <CardHeader
          title={t('Uso de IA')}
          description={t('Tokens por dia e por hora neste workspace. Mede cadência e custo; não guarda prompts.')}
          action={uso ? <Badge variant={uso.budget?.over ? 'danger' : uso.budget?.warn ? 'warning' : 'accent'}>{tf('{n} tokens hoje', { n: uso.today ?? 0 })}</Badge> : null}
        />
        {!uso ? (
          <Skeleton w="w-2/3" h="h-9" />
        ) : (
          <div className="mt-3 space-y-3">
            {uso.budget?.limit > 0 && (
              <div>
                <Progress
                  value={Math.min(100, uso.budget.pct || 0)}
                  tone={uso.budget.over ? 'danger' : uso.budget.warn ? 'warning' : 'accent'}
                  label={t('Teto diário')}
                />
                <p className="mt-1 text-xs text-fg-muted">
                  {tf('{usado} de {limite} tokens hoje ({pct}%).', {
                    usado: uso.budget.used, limite: uso.budget.limit, pct: uso.budget.pct,
                  })}
                </p>
              </div>
            )}
            <div>
              <p className="text-xs font-semibold uppercase tracking-wide text-fg-muted">{t('Hoje, por hora')}</p>
              <div className="mt-1 flex h-16 items-end gap-0.5" aria-hidden="true">
                {(uso.hours || []).map((v, h) => (
                  <div
                    key={h}
                    title={`${String(h).padStart(2, '0')}h: ${v} tokens`}
                    className={`flex-1 rounded-sm ${v ? 'bg-accent' : 'bg-surface-2'}`}
                    style={{ height: `${v ? Math.max(6, Math.round((v / maxHora) * 100)) : 4}%` }}
                  />
                ))}
              </div>
            </div>
            <div className="grid gap-1 sm:grid-cols-2">
              {(uso.features || []).slice(0, 8).map((f) => (
                <div key={f.feature} className="flex items-center justify-between text-xs">
                  <span className="truncate text-fg-muted">{f.feature}</span>
                  <span className="tabular-nums text-fg">{f.total}</span>
                </div>
              ))}
            </div>
            <p className="text-xs text-fg-muted">
              {tf('Últimos 7 dias: {n} tokens.', { n: uso.total ?? 0 })}
            </p>
          </div>
        )}
      </Card>

      <Card>
        <CardHeader
          title={t('Backup do banco')}
          description={t('A API copia o banco do workspace ativo para a pasta de backup do servidor. Nada é gravado pelo navegador.')}
          action={(
            <Button onClick={fazerBackup} loading={backupando}>
              {backupando ? t('Fazendo backup...') : t('Fazer backup agora')}
            </Button>
          )}
        />

        {backupDir && (
          <p className="mt-3 text-xs text-fg-muted">
            {t('Destino:')} <code className="font-mono text-fg">{backupDir}</code>
          </p>
        )}

        {ultimoBackup && (
          <p className="mt-1 text-xs text-fg-muted">
            {t('Último backup:')} <span className="font-medium text-fg">{ultimoBackup.file}</span>
            {' · '}
            {tamanho(ultimoBackup.bytes)}
          </p>
        )}

        {backups.length > 0 && (
          <div className="mt-4">
            <SectionTitle>{t('Últimos backups')}</SectionTitle>
            <div className="mt-2 space-y-1">
              {backups.slice(0, 5).map((b) => (
                <div key={b.file} className="flex flex-wrap items-center gap-2 text-sm">
                  <span className="text-fg-muted">{(b.createdAt || '').replace('T', ' ')}</span>
                  <span className="text-xs text-fg-subtle">{tamanho(b.bytes)}</span>
                  <code className="font-mono text-xs text-fg-muted">{b.file}</code>
                  <span className="flex-1" />
                  <Button as="a" href={backupDownloadUrl(b.file)} download variant="link" size="sm">
                    {t('Baixar')}
                  </Button>
                </div>
              ))}
            </div>
          </div>
        )}

        {backups.length === 0 && (
          <p className="mt-3 text-xs text-fg-muted">{t('Nenhum backup ainda.')}</p>
        )}
      </Card>

      <Card>
        <div className="max-w-xs">
          <Field label={t('Idioma')} hint={t('Também afeta o app desktop (após reiniciar).')}>
            <Select
              value={settings.language || 'pt'}
              onValueChange={async (value) => {
                await apply({ language: value })
                window.location.reload()
              }}
              options={[
                { value: 'pt', label: t('Português') },
                { value: 'en', label: t('English') },
              ]}
            />
          </Field>
        </div>
      </Card>

      <Card>
        <CardHeader title={t('Provedores de IA')} />

        <p className="mt-1 text-xs text-fg-muted">
          {tf('Configuração exclusiva do workspace {nome} — as chaves de outros workspaces não são usadas aqui.', {
            nome: settings.workspaceName || settings.workspaceId || '—',
          })}
        </p>

        {current?.kind === 'claude-cli' && (
          <p className={`mt-2 text-xs ${settings.claudeCli?.found ? 'text-success' : 'text-warning'}`}>
            {settings.claudeCli?.found
              ? tf('Claude Code encontrado: {versao}. Usa a assinatura logada nesta máquina (sem API key).', {
                versao: settings.claudeCli.version || '?',
              })
              : (settings.claudeCli?.message || t('CLI do Claude Code não encontrado.'))}
          </p>
        )}

        <div className="mt-4 space-y-4">
          <div className="max-w-sm">
            <Select
              value={selectedProviderId || settings.aiProviders?.[0]?.id || ''}
              onValueChange={setSelectedProviderId}
              ariaLabel={t('Provedores de IA')}
              options={settings.aiProviders.map((p) => ({ value: p.id, label: p.name }))}
            />
          </div>

          {current && (
            <>
              <div className="grid gap-4 sm:grid-cols-2">
                <Field label={t('Nome')}>
                  <Input
                    placeholder={t('Nome')}
                    value={current.name || ''}
                    onChange={(e) => editProvider(current.id, 'name', e.target.value)}
                  />
                </Field>

                {current.kind !== 'claude-cli' && (
                  <>
                    <Field label="Base URL">
                      <Input
                        placeholder="Base URL"
                        value={current.base_url || ''}
                        onChange={(e) => editProvider(current.id, 'base_url', e.target.value)}
                      />
                    </Field>

                    <Field
                      label="API Key"
                      hint={current.hasKey ? t('Chave salva — deixe vazio para manter.') : undefined}
                    >
                      <Input
                        type="password"
                        placeholder={current.hasKey ? t('Salva — vazio mantém') : 'API Key'}
                        value={current.api_key || ''}
                        onChange={(e) => editProvider(current.id, 'api_key', e.target.value)}
                      />
                    </Field>
                  </>
                )}

                <Field
                  label="Model"
                  hint={current.kind === 'claude-cli' ? t('Vazio = padrão da assinatura; aceita sonnet, opus ou haiku.') : undefined}
                >
                  <Input
                    placeholder="Model"
                    value={current.model || ''}
                    onChange={(e) => editProvider(current.id, 'model', e.target.value)}
                  />
                </Field>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <Button variant="secondary" onClick={onTestConnection} loading={testando}>
                  <Icon name="activity" size={14} />
                  {t('Testar conexão')}
                </Button>
                <Button variant="secondary" onClick={onListModels} loading={listando}>
                  <Icon name="layers" size={14} />
                  {t('Listar modelos')}
                </Button>
                <Button variant="secondary" onClick={onVerifyModel} loading={verificando}>
                  <Icon name="check" size={14} />
                  {t('Verificar modelo')}
                </Button>
              </div>

              <p className="text-xs text-fg-muted">
                {t('Testar conexão chama /models. Verificar modelo faz uma chamada real mínima (custa 1 token). O modelo listado pode ser selecionado na lista.')}
              </p>
            </>
          )}

          <div className="flex justify-end">
            <Button
              onClick={() =>
                apply(
                  // hasKey é só leitura (a API nunca devolve a chave); vazio mantém.
                  { aiProviders: settings.aiProviders.map(({ hasKey, ...p }) => p), activeProviderId: selectedProviderId },
                  t('Provedores salvos')
                )
              }
            >
              {t('Salvar')}
            </Button>
          </div>
        </div>
      </Card>

      <Card>
        <CardHeader
          title={t('Reuniões')}
          description={t('Quanto do projeto entra no contexto da reunião: cards em andamento (mais parados), atrasados e registros recentes da daily.')}
        />

        <div className="mt-4 space-y-4">
          <div className="max-w-xs">
            <Field label="Whisper">
              <Select
                value={settings.whisperModel || 'tiny'}
                onValueChange={(value) => apply({ whisperModel: value }, t('Modelo salvo'))}
                options={[
                  { value: 'tiny', label: 'tiny' },
                  { value: 'base', label: 'base' },
                  { value: 'small', label: 'small' },
                  { value: 'medium', label: 'medium' },
                  { value: 'large-v3', label: 'large-v3' },
                ]}
              />
            </Field>
          </div>

          <div className="flex flex-wrap items-end gap-3">
            <span className="text-xs font-semibold uppercase tracking-wide text-fg-muted">
              {t('Contexto do copiloto (board e dailies):')}
            </span>
            {[
              ['cards', t('cards parados')],
              ['overdue', t('atrasados')],
              ['dailies', t('dailies')],
            ].map(([campo, rotulo]) => (
              <Field key={campo} label={rotulo} className="w-20">
                <Input
                  type="number"
                  min="1"
                  max="50"
                  value={(settings.meetingContext || {})[campo] ?? ''}
                  onChange={(e) => apply({
                    meetingContext: { ...(settings.meetingContext || {}), [campo]: Number(e.target.value) },
                  })}
                />
              </Field>
            ))}
          </div>
        </div>
      </Card>

      {coach && (
        <Card>
          <CardHeader
            title={(
              <span className="inline-flex items-center gap-2">
                <Icon name="sparkles" size={14} />
                {t('Coach proativo')}
              </span>
            )}
            description={t('O agente dá dicas curtas e acionáveis ao longo do dia, com base no seu board e TODOs. Requer um provedor de IA ativo.')}
          />

          <div className="mt-4 space-y-4">
            <Switch
              label={t('Ativar dicas proativas do agente')}
              checked={coach.enabled !== false}
              onCheckedChange={(value) => saveCoach({ enabled: value })}
            />

            <div className="max-w-40">
              <Field label={t('Intervalo (minutos):')}>
                <Input
                  type="number"
                  min="15"
                  max="480"
                  value={coach.interval_min || 90}
                  onChange={(e) => setCoach({ ...coach, interval_min: Number(e.target.value) })}
                  onBlur={(e) => saveCoach({ interval_min: Number(e.target.value) })}
                />
              </Field>
            </div>
          </div>
        </Card>
      )}

      <Dialog
        open={modelosOpen}
        onOpenChange={setModelosOpen}
        title={t('Modelos disponíveis')}
        description={t('Selecione o modelo')}
        footer={(
          <>
            <Button variant="secondary" onClick={() => setModelosOpen(false)}>
              {t('Cancelar')}
            </Button>
            <Button onClick={usarModelo} disabled={!modeloEscolhido}>
              {t('Usar')}
            </Button>
          </>
        )}
      >
        <Select
          value={modeloEscolhido}
          onValueChange={setModeloEscolhido}
          ariaLabel={t('Selecione o modelo')}
          placeholder={t('Selecione o modelo')}
          options={modelos.map((m) => ({ value: m, label: m }))}
        />
      </Dialog>

      <Dialog
        open={Boolean(resultado)}
        onOpenChange={(open) => { if (!open) setResultado(null) }}
        title={resultado?.ok ? t('Conectado') : t('Falhou')}
        footer={<Button onClick={() => setResultado(null)}>{t('Fechar')}</Button>}
      >
        <p className="whitespace-pre-wrap break-words text-base text-fg-muted">{resultado?.msg}</p>
      </Dialog>
    </div>
  )
}
