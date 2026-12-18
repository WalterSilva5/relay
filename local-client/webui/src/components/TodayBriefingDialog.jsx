import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  apiError, getTodayBriefing, markTodayBriefingSeen, saveTodayPlan,
} from '../api'
import { t, tf } from '../i18n'
import { Badge, Button, Checkbox, Dialog, Spinner, Textarea, useToast } from '../ui'

// Abertura do dia no board: na primeira vez que o board do projeto é aberto
// no dia, mostra o resumo do que está pendente e pergunta o que mais entra no
// plano. O resultado vai para a aba "Para Hoje" dentro de TODOs.

function parseLinha(linha) {
  const limpa = String(linha || '').trim().replace(/^[-•*\s]+/, '').trim()
  if (!limpa) return null
  let m = limpa.match(/^(\d{1,2}):(\d{2})\s*[-–—:]?\s+(.+)$/)
  if (!m) m = limpa.match(/^(\d{1,2})[hH](\d{2})?\s*[-–—:]?\s+(.+)$/)
  if (m) {
    const hh = String(Number(m[1])).padStart(2, '0')
    const mm = m[2] || '00'
    return { text: m[3].trim(), time: `${hh}:${mm}` }
  }
  m = limpa.match(/^(.*?)\s+(?:às|as|@)\s*(\d{1,2})[:hH](\d{2})\s*$/)
  if (m) {
    const hh = String(Number(m[2])).padStart(2, '0')
    return { text: m[1].trim(), time: `${hh}:${m[3]}` }
  }
  return { text: limpa, time: '' }
}

export default function TodayBriefingDialog({ projectId }) {
  const [aberto, setAberto] = useState(false)
  const [preparando, setPreparando] = useState(false)
  const [briefing, setBriefing] = useState(null)
  const ignorarRef = useRef(false)
  const [marcados, setMarcados] = useState(() => new Set())
  const [outros, setOutros] = useState('')
  const [horarios, setHorarios] = useState('')
  const [salvando, setSalvando] = useState(false)
  const [erro, setErro] = useState('')
  const toast = useToast()
  const nav = useNavigate()

  useEffect(() => {
    let vivo = true
    setAberto(false)
    setBriefing(null)
    setPreparando(false)
    ignorarRef.current = false
    if (!projectId) return undefined
    setPreparando(true)
    getTodayBriefing(projectId)
      .then((b) => {
        if (!vivo || !b?.shouldAsk || ignorarRef.current) return
        setBriefing(b)
        setMarcados(new Set((b.suggestions || []).filter((s) => s.checked).map((s) => s.key)))
        setOutros('')
        setHorarios('')
        setErro('')
        setAberto(true)
      })
      .catch(() => {})
      .finally(() => { if (vivo) setPreparando(false) })
    return () => { vivo = false }
  }, [projectId])

  const alternar = (chave) => {
    setMarcados((atual) => {
      const novo = new Set(atual)
      if (novo.has(chave)) novo.delete(chave)
      else novo.add(chave)
      return novo
    })
  }

  const agoraNao = () => {
    if (preparando) {
      ignorarRef.current = true
      setPreparando(false)
      return
    }
    markTodayBriefingSeen(projectId).catch(() => {})
    setAberto(false)
  }

  const montar = async () => {
    setSalvando(true)
    setErro('')
    try {
      const itens = []
      for (const s of briefing?.suggestions || []) {
        if (!marcados.has(s.key)) continue
        itens.push({
          text: s.code ? `${s.code} ${s.text}` : s.text,
          time: s.time || '',
          source: s.source || 'board',
          taskCode: s.code || '',
          projectId: s.projectId ?? projectId,
        })
      }
      for (const linha of `${outros}\n${horarios}`.split('\n')) {
        const item = parseLinha(linha)
        if (item) itens.push({ ...item, source: 'manual', projectId })
      }
      if (!itens.length) {
        setErro(t('Selecione ou escreva pelo menos um item para hoje.'))
        return
      }
      await saveTodayPlan({ projectId, items: itens })
      setAberto(false)
      toast?.({ title: tf('Para Hoje montado com {n} item(ns).', { n: itens.length }), tone: 'success' })
      nav('/todos?tab=hoje')
    } catch (e) {
      setErro(apiError(e))
    } finally {
      setSalvando(false)
    }
  }

  const sugestoes = briefing?.suggestions || []
  const perguntas = briefing?.questions || []

  return (
    <Dialog
      open={aberto || preparando}
      onOpenChange={(v) => { if (!v) agoraNao() }}
      title={t('Para Hoje — o que vamos fazer hoje?')}
      size="lg"
    >
      {preparando && !briefing && (
        <div className="flex flex-col items-center gap-3 py-8 text-center" role="status" aria-live="polite">
          <Spinner size="lg" label={t('Preparando o Para Hoje…')} />
          <p className="text-sm font-medium text-fg">{t('Preparando o Para Hoje…')}</p>
          <p className="text-xs text-fg-muted">
            {t('Atualizando o board remoto, PRs e pendências do dia anterior.')}
          </p>
        </div>
      )}
      {briefing && (
        <div className="space-y-4">
          <p className="text-sm text-fg-muted">
            {briefing.projectName
              ? tf('Resumo de {projeto} para {data}. Marque o que entra no dia e responda o que mais está pendente.', {
                projeto: briefing.projectName, data: briefing.date,
              })
              : tf('Resumo para {data}. Marque o que entra no dia e responda o que mais está pendente.', {
                data: briefing.date,
              })}
          </p>

          {briefing.remote && (
            briefing.remote.ok ? (
              <p className="text-xs text-fg-muted">
                {tf('Remoto atualizado: {atualizados} atualizado(s), {novos} novo(s), {movimentos} movimento(s) · {prs} PR(s) aberto(s).', {
                  atualizados: briefing.remote.updated ?? 0,
                  novos: briefing.remote.created ?? 0,
                  movimentos: (briefing.remote.movements || []).length,
                  prs: (briefing.remote.prs || []).length,
                })}
              </p>
            ) : briefing.remote.configured ? (
              <p className="text-xs text-warning">
                {tf('Não deu para atualizar o remoto: {erro}', { erro: briefing.remote.error || '?' })}
              </p>
            ) : (
              <p className="text-xs text-fg-muted">{t('Sem board remoto configurado — sugestões apenas dos dados locais.')}</p>
            )
          )}

          {sugestoes.length > 0 ? (
            <div>
              <p className="text-xs font-semibold uppercase tracking-wide text-fg-muted">{t('Itens a fazer')}</p>
              <div className="mt-1.5 max-h-56 space-y-1 overflow-y-auto">
                {sugestoes.map((s) => (
                  <div key={s.key} className="flex items-start gap-2 rounded-md border border-border px-2 py-1.5">
                    <div className="pt-0.5">
                      <Checkbox
                        checked={marcados.has(s.key)}
                        onCheckedChange={() => alternar(s.key)}
                        label=""
                      />
                    </div>
                    <div className="min-w-0 flex-1">
                      <p className="text-sm text-fg">
                        {s.code && <span className="mr-1 font-semibold">{s.code}</span>}
                        {s.text}
                      </p>
                      <p className="flex flex-wrap items-center gap-1 text-xs text-fg-muted">
                        {s.projectKey && <span>{s.projectKey}</span>}
                        {s.time && <span>· {s.time}</span>}
                        <Badge variant={s.urgent ? 'warning' : 'neutral'} size="sm">{s.reason}</Badge>
                      </p>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <p className="text-sm text-fg-muted">{t('Nenhum item pendente no board hoje.')}</p>
          )}

          {perguntas.map((q, i) => (
            <div key={q.id || i}>
              <p className="text-sm font-medium text-fg">{q.question}</p>
              {q.hint && <p className="text-xs text-fg-muted">{q.hint}</p>}
              <Textarea
                rows={i === 0 ? 3 : 2}
                value={i === 0 ? outros : horarios}
                onChange={(e) => (i === 0 ? setOutros(e.target.value) : setHorarios(e.target.value))}
                placeholder={q.hint || t('Um item por linha…')}
                className="mt-1 text-sm"
              />
            </div>
          ))}

          {erro && <p className="text-sm text-danger">{erro}</p>}

          <div className="flex flex-wrap items-center justify-end gap-2">
            {salvando && (
              <span className="mr-auto flex items-center gap-1.5 text-xs text-fg-muted" role="status">
                <Spinner size="xs" />
                {t('Montando Para Hoje…')}
              </span>
            )}
            <Button variant="ghost" onClick={agoraNao} disabled={salvando}>{t('Agora não')}</Button>
            <Button onClick={montar} loading={salvando} disabled={salvando}>
              {salvando ? t('Montando Para Hoje…') : t('Montar Para Hoje')}
            </Button>
          </div>
        </div>
      )}
    </Dialog>
  )
}
