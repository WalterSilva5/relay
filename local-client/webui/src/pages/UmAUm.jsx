import { useEffect, useMemo, useState } from 'react'
import {
  analyzeOneOnOne,
  apiError,
  archivePerson,
  createOneOnOne,
  createPerson,
  generateOneOnOnePlan,
  getOneOnOne,
  getOneOnOnes,
  getPeople,
  getPersonDoc,
  getPersonDocs,
  updateOneOnOne,
  updatePerson,
} from '../api'
import { t, tf } from '../i18n'
import Icon from '../components/Icon.jsx'
import {
  Badge, Button, Card, CardHeader, Checkbox, Dialog, EmptyState, Field, Input,
  PageHeader, Select, Skeleton, Textarea, useToast,
} from '../ui'

const FASES = [
  ['antes', 'Antes'],
  ['durante', 'Durante'],
  ['depois', 'Depois'],
]

function fmtData(iso) {
  if (!iso) return ''
  const [a, m, d] = String(iso).slice(0, 10).split('-')
  return d && m && a ? `${d}/${m}/${a}` : iso
}

function hojeISO() {
  const d = new Date()
  const p = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`
}

export default function UmAUm({ embedded = false } = {}) {
  const [people, setPeople] = useState([])
  const [personId, setPersonId] = useState(null)
  const [person, setPerson] = useState(null)
  const [meetings, setMeetings] = useState([])
  const [meetingId, setMeetingId] = useState(null)
  const [meeting, setMeeting] = useState(null)
  const [docs, setDocs] = useState(null)
  const [docView, setDocView] = useState(null)
  const [erro, setErro] = useState('')
  const [carregando, setCarregando] = useState(true)
  const [salvando, setSalvando] = useState(false)
  const [ia, setIa] = useState('')
  const [pessoaOpen, setPessoaOpen] = useState(false)
  const [pessoaForm, setPessoaForm] = useState({ name: '', role: '', isLeader: true, docDir: '' })
  const [editandoPessoa, setEditandoPessoa] = useState(null)
  const toast = useToast()

  const carregarPessoas = async (selecionar) => {
    const lista = await getPeople()
    setPeople(lista)
    const alvo = selecionar ?? personId ?? lista[0]?.id ?? null
    setPersonId(alvo)
    if (alvo) await carregarPessoa(alvo)
    else {
      setPerson(null)
      setMeetings([])
      setMeeting(null)
      setDocs(null)
    }
  }

  const carregarPessoa = async (id) => {
    const p = people.find((x) => x.id === id) || (await getPeople()).find((x) => x.id === id)
    setPerson(p || null)
    if (!p) return
    const [ms, ds] = await Promise.all([getOneOnOnes(id), getPersonDocs(id).catch(() => null)])
    setMeetings(ms)
    setDocs(ds)
    const alvo = ms[0]?.id ?? null
    setMeetingId(alvo)
    setMeeting(alvo ? await getOneOnOne(alvo) : null)
  }

  useEffect(() => {
    carregarPessoas()
      .catch((e) => setErro(apiError(e)))
      .finally(() => setCarregando(false))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const abrirPessoa = async (id) => {
    setErro('')
    setPersonId(id)
    try {
      await carregarPessoa(id)
    } catch (e) {
      setErro(apiError(e))
    }
  }

  const abrirEncontro = async (id) => {
    setErro('')
    setMeetingId(id)
    try {
      setMeeting(await getOneOnOne(id))
    } catch (e) {
      setErro(apiError(e))
    }
  }

  const novaPessoa = () => {
    setEditandoPessoa(null)
    setPessoaForm({ name: '', role: '', isLeader: true, docDir: '' })
    setPessoaOpen(true)
  }

  const editarPessoa = () => {
    if (!person) return
    setEditandoPessoa(person)
    setPessoaForm({
      name: person.name, role: person.role || '',
      isLeader: !!person.isLeader, docDir: person.docDir || '',
    })
    setPessoaOpen(true)
  }

  const salvarPessoa = async () => {
    setSalvando(true)
    setErro('')
    try {
      const body = { ...pessoaForm, name: pessoaForm.name.trim() }
      const salva = editandoPessoa
        ? await updatePerson(editandoPessoa.id, body)
        : await createPerson(body)
      setPessoaOpen(false)
      await carregarPessoas(salva.id)
      toast?.({ title: t('Pessoa salva.'), tone: 'success' })
    } catch (e) {
      setErro(apiError(e))
    } finally {
      setSalvando(false)
    }
  }

  const arquivarPessoa = async () => {
    if (!person) return
    try {
      await archivePerson(person.id)
      setPersonId(null)
      await carregarPessoas()
      toast?.({ title: t('Pessoa arquivada.'), tone: 'success' })
    } catch (e) {
      setErro(apiError(e))
    }
  }

  const novoEncontro = async () => {
    if (!person) return
    setErro('')
    try {
      const novo = await createOneOnOne(person.id, { date: hojeISO() })
      await carregarPessoa(person.id)
      await abrirEncontro(novo.id)
      toast?.({ title: t('1:1 criado.'), tone: 'success' })
    } catch (e) {
      setErro(apiError(e))
    }
  }

  const salvarEncontro = async () => {
    if (!meeting) return
    setSalvando(true)
    setErro('')
    try {
      const salvo = await updateOneOnOne(meeting.id, {
        date: meeting.date,
        status: meeting.status,
        mode: meeting.mode,
        notes: meeting.notes,
        transcript: meeting.transcript,
        agreements: meeting.agreements,
        checklist: meeting.checklist,
      })
      setMeeting(salvo)
      setMeetings((atual) => atual.map((m) => (m.id === salvo.id ? salvo : m)))
      toast?.({ title: t('1:1 salvo.'), tone: 'success' })
    } catch (e) {
      setErro(apiError(e))
    } finally {
      setSalvando(false)
    }
  }

  const gerarPlano = async () => {
    if (!meeting) return
    setIa('plan')
    setErro('')
    try {
      const d = await generateOneOnOnePlan(meeting.id)
      setMeeting(d)
      setDocs(await getPersonDocs(meeting.personId).catch(() => docs))
      toast?.({ title: d.path ? tf('Plano salvo em {path}', { path: d.path }) : t('Plano gerado.'), tone: 'success' })
    } catch (e) {
      setErro(apiError(e))
    } finally {
      setIa('')
    }
  }

  const analisar = async () => {
    if (!meeting) return
    setIa('analyze')
    setErro('')
    try {
      const d = await analyzeOneOnOne(meeting.id, { transcript: meeting.transcript })
      setMeeting(d)
      setDocs(await getPersonDocs(meeting.personId).catch(() => docs))
      toast?.({ title: d.path ? tf('Análise salva em {path}', { path: d.path }) : t('Análise gerada.'), tone: 'success' })
    } catch (e) {
      setErro(apiError(e))
    } finally {
      setIa('')
    }
  }

  const alternarItem = (id) => {
    setMeeting((atual) => atual ? {
      ...atual,
      checklist: atual.checklist.map((it) => (it.id === id ? { ...it, done: !it.done } : it)),
    } : atual)
  }

  const abrirDoc = async (nome, kind) => {
    if (kind === 'pdf') {
      toast?.({ title: t('PDF fica no diretório da pessoa.'), tone: 'info' })
      return
    }
    try {
      const d = await getPersonDoc(personId, nome)
      setDocView(d)
    } catch (e) {
      setErro(apiError(e))
    }
  }

  const feitos = useMemo(() => {
    if (!meeting) return { done: 0, total: 0 }
    const total = meeting.checklist.length
    const done = meeting.checklist.filter((x) => x.done).length
    return { done, total }
  }, [meeting])

  return (
    <div className="space-y-6">
      {embedded ? (
        <div className="flex justify-end">
          <Button onClick={novaPessoa}><Icon name="users" size={16} /> {t('Nova pessoa')}</Button>
        </div>
      ) : (
        <PageHeader
          title={t('1:1')}
          description={t('Conversas de carreira e PDI, por pessoa — sem projeto, sem métricas.')}
          actions={<Button onClick={novaPessoa}><Icon name="users" size={16} /> {t('Nova pessoa')}</Button>}
        />
      )}

      {erro && <div role="alert" className="rounded-md border border-danger/30 bg-danger-soft px-3 py-2 text-sm text-danger">{erro}</div>}

      {carregando ? (
        <Skeleton w="w-full" h="h-40" />
      ) : people.length === 0 ? (
        <EmptyState
          icon={<Icon name="users" size={20} />}
          title={t('Nenhuma pessoa cadastrada.')}
          description={t('Cadastre a pessoa e aponte o diretório de documentos dela (vault).')}
          action={<Button onClick={novaPessoa}>{t('Nova pessoa')}</Button>}
        />
      ) : (
        <div className="grid gap-4 lg:grid-cols-[260px_1fr] lg:items-start">
          <Card padding="sm">
            <div className="space-y-1">
              {people.map((p) => (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => abrirPessoa(p.id)}
                  className={`w-full rounded-md border px-3 py-2 text-left transition-colors ${p.id === personId ? 'border-accent bg-accent-soft' : 'border-transparent hover:bg-surface-2'}`}
                >
                  <span className="block text-sm font-semibold text-fg">{p.name}</span>
                  <span className="block truncate text-xs text-fg-muted">{p.role || t('sem papel')}</span>
                  {!p.docDirValid && <span className="mt-1 block text-xs text-warning">{t('diretório não configurado')}</span>}
                </button>
              ))}
            </div>
          </Card>

          {person && (
            <div className="space-y-4">
              <Card>
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="min-w-0">
                    <h2 className="text-lg font-bold text-fg">{person.name}</h2>
                    <p className="text-sm text-fg-muted">{person.role || t('sem papel')} · {person.isLeader ? t('você conduz') : t('você participa')}</p>
                    <p className="mt-1 break-all text-xs text-fg-muted">{person.docDir || t('Diretório de documentos não configurado.')}</p>
                    {!person.docDirValid && person.docDir && <p className="text-xs text-warning">{t('O diretório não existe no disco.')}</p>}
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <Button variant="secondary" size="sm" onClick={editarPessoa}>{t('Editar pessoa')}</Button>
                    <Button variant="ghost" size="sm" onClick={arquivarPessoa}>{t('Arquivar')}</Button>
                  </div>
                </div>
                {docs?.items?.length > 0 && (
                  <div className="mt-3 border-t border-border pt-2">
                    <p className="text-xs font-semibold uppercase tracking-wide text-fg-muted">{tf('Documentos ({n})', { n: docs.items.length })}</p>
                    <div className="mt-1 flex flex-wrap gap-1.5">
                      {docs.items.slice(0, 12).map((d) => (
                        <button
                          key={d.name}
                          type="button"
                          onClick={() => abrirDoc(d.name, d.kind)}
                          className="max-w-full truncate rounded border border-border bg-surface-2 px-2 py-0.5 text-xs text-fg-muted hover:text-fg"
                          title={d.name}
                        >
                          {d.name}
                        </button>
                      ))}
                    </div>
                  </div>
                )}
              </Card>

              <div className="grid gap-4 lg:grid-cols-[220px_1fr] lg:items-start">
                <Card padding="sm">
                  <div className="mb-2 flex items-center justify-between">
                    <span className="text-xs font-semibold uppercase tracking-wide text-fg-muted">{t('Encontros')}</span>
                    <Button size="sm" onClick={novoEncontro}>{t('Novo')}</Button>
                  </div>
                  {meetings.length === 0 ? (
                    <p className="text-xs text-fg-muted">{t('Nenhum 1:1 ainda.')}</p>
                  ) : (
                    <div className="space-y-1">
                      {meetings.map((m) => (
                        <button
                          key={m.id}
                          type="button"
                          onClick={() => abrirEncontro(m.id)}
                          className={`w-full rounded-md border px-2 py-1.5 text-left text-xs ${m.id === meetingId ? 'border-accent bg-accent-soft' : 'border-transparent hover:bg-surface-2'}`}
                        >
                          <span className="block font-semibold text-fg">{fmtData(m.date)}</span>
                          <Badge variant={m.status === 'DONE' ? 'success' : 'warning'}>{m.status === 'DONE' ? t('realizado') : t('preparando')}</Badge>
                        </button>
                      ))}
                    </div>
                  )}
                </Card>

                {meeting ? (
                  <Card>
                    <CardHeader
                      title={tf('1:1 de {data}', { data: fmtData(meeting.date) })}
                      description={meeting.mode === 'PARTICIPANT' ? t('Você é o entrevistado.') : t('Você conduz a conversa.')}
                      action={<Badge variant={feitos.done === feitos.total && feitos.total ? 'success' : 'neutral'}>{feitos.done}/{feitos.total} {t('no checklist')}</Badge>}
                    />
                    <div className="mt-3 grid gap-3 sm:grid-cols-3">
                      <Field label={t('Data')}>
                        <Input type="date" value={meeting.date} onChange={(e) => setMeeting({ ...meeting, date: e.target.value })} />
                      </Field>
                      <Field label={t('Status')}>
                        <Select
                          value={meeting.status}
                          onValueChange={(v) => setMeeting({ ...meeting, status: v })}
                          options={[{ value: 'PREP', label: t('Preparando') }, { value: 'DONE', label: t('Realizado') }]}
                        />
                      </Field>
                      <Field label={t('Papel')}>
                        <Select
                          value={meeting.mode}
                          onValueChange={(v) => setMeeting({ ...meeting, mode: v })}
                          options={[{ value: 'LEAD', label: t('Você conduz') }, { value: 'PARTICIPANT', label: t('Você participa') }]}
                        />
                      </Field>
                    </div>

                    <div className="mt-3 grid gap-4 lg:grid-cols-2">
                      {FASES.map(([fase, rotulo]) => {
                        const itens = meeting.checklist.filter((x) => x.phase === fase)
                        if (!itens.length) return null
                        return (
                          <div key={fase}>
                            <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-fg-muted">{t(rotulo)}</p>
                            <div className="space-y-1">
                              {itens.map((item) => (
                                <Checkbox
                                  key={item.id}
                                  checked={item.done}
                                  onCheckedChange={() => alternarItem(item.id)}
                                  label={item.label}
                                />
                              ))}
                            </div>
                          </div>
                        )
                      })}
                    </div>

                    <div className="mt-4 space-y-3">
                      <Field label={t('Notas da preparação')} hint={t('O que você quer levar; entra no contexto do plano.')}>
                        <Textarea rows={4} value={meeting.notes} onChange={(e) => setMeeting({ ...meeting, notes: e.target.value })} />
                      </Field>
                      <Field label={t('Transcrição / notas da conversa')} hint={t('Cole a transcrição (ou as notas) para a análise.')}>
                        <Textarea rows={4} value={meeting.transcript} onChange={(e) => setMeeting({ ...meeting, transcript: e.target.value })} />
                      </Field>
                      <Field label={t('Acordos e próximos passos')}>
                        <Textarea rows={3} value={meeting.agreements} onChange={(e) => setMeeting({ ...meeting, agreements: e.target.value })} />
                      </Field>
                    </div>

                    <div className="mt-3 flex flex-wrap items-center gap-2">
                      <Button onClick={salvarEncontro} loading={salvando} disabled={salvando}>{t('Salvar')}</Button>
                      <Button variant="secondary" onClick={gerarPlano} loading={ia === 'plan'} disabled={!!ia}>
                        <Icon name="sparkles" size={14} /> {t('Gerar plano (IA)')}
                      </Button>
                      <Button variant="secondary" onClick={analisar} loading={ia === 'analyze'} disabled={!!ia}>
                        <Icon name="sparkles" size={14} /> {t('Analisar (IA)')}
                      </Button>
                    </div>

                    {meeting.plan && (
                      <div className="mt-4 border-t border-border pt-3">
                        <p className="text-xs font-semibold uppercase tracking-wide text-fg-muted">{t('Plano gerado')}{meeting.planPath ? ` · ${meeting.planPath}` : ''}</p>
                        <pre className="mt-1 max-h-80 overflow-auto whitespace-pre-wrap text-sm text-fg">{meeting.plan}</pre>
                      </div>
                    )}
                    {meeting.analysis && (
                      <div className="mt-4 border-t border-border pt-3">
                        <p className="text-xs font-semibold uppercase tracking-wide text-fg-muted">{t('Análise gerada')}{meeting.analysisPath ? ` · ${meeting.analysisPath}` : ''}</p>
                        <pre className="mt-1 max-h-80 overflow-auto whitespace-pre-wrap text-sm text-fg">{meeting.analysis}</pre>
                      </div>
                    )}
                  </Card>
                ) : (
                  <EmptyState title={t('Nenhum 1:1 selecionado.')} description={t('Crie um encontro para preparar a conversa.')} />
                )}
              </div>
            </div>
          )}
        </div>
      )}

      <Dialog open={pessoaOpen} onOpenChange={setPessoaOpen} title={editandoPessoa ? t('Editar pessoa') : t('Nova pessoa')}>
        <div className="space-y-3">
          <Field label={t('Nome')}>
            <Input value={pessoaForm.name} onChange={(e) => setPessoaForm({ ...pessoaForm, name: e.target.value })} autoFocus />
          </Field>
          <Field label={t('Papel / função')}>
            <Input value={pessoaForm.role} onChange={(e) => setPessoaForm({ ...pessoaForm, role: e.target.value })} placeholder={t('Ex.: Desenvolvedor, Analista…')} />
          </Field>
          <Field
            label={t('Diretório de documentos (vault)')}
            hint={t('Pasta com preparação, plano, análise, transcrição e PDI desta pessoa.')}
          >
            <Input value={pessoaForm.docDir} onChange={(e) => setPessoaForm({ ...pessoaForm, docDir: e.target.value })} placeholder="/home/usuario/.../um-a-um/pessoa" />
          </Field>
          <Checkbox
            checked={!!pessoaForm.isLeader}
            onCheckedChange={(v) => setPessoaForm({ ...pessoaForm, isLeader: !!v })}
            label={t('Você conduz o 1:1 desta pessoa')}
            description={t('Desmarcado = você é o entrevistado (o líder conduz).')}
          />
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setPessoaOpen(false)} disabled={salvando}>{t('Cancelar')}</Button>
            <Button onClick={salvarPessoa} loading={salvando} disabled={salvando || !pessoaForm.name.trim()}>{t('Salvar')}</Button>
          </div>
        </div>
      </Dialog>

      <Dialog open={!!docView} onOpenChange={(v) => { if (!v) setDocView(null) }} title={docView?.name || t('Documento')} size="lg">
        <pre className="max-h-[70vh] overflow-auto whitespace-pre-wrap text-sm text-fg">{docView?.content || ''}</pre>
      </Dialog>
    </div>
  )
}
