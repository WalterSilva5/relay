import { useEffect, useRef, useState } from 'react'
import { apiError, askDayClosingQuestions, closeDay, getDayClosing, summarizeDayClosing } from '../api'
import { t, tf } from '../i18n'
import { Button, Dialog, Textarea, useToast } from '../ui'

// Fechamento do dia em 3 passos: colar o doc → responder às perguntas
// (autocrítica, melhorias, amanhã, bloqueios) → síntese + encerrar.
// Cancelar só adia por 10 minutos; encerrar para os lembretes.
const CHAVE_ULTIMO = 'relay.dayclosing.last'
const INTERVALO_MS = 10 * 60 * 1000
const HORA_PADRAO = 18

const PASSOS = ['doc', 'perguntas', 'sintese']

export default function DayClosingDialog() {
  const [aberto, setAberto] = useState(false)
  const [estado, setEstado] = useState(null)
  const [passo, setPasso] = useState('doc')
  const [doc, setDoc] = useState('')
  const [perguntas, setPerguntas] = useState([])
  const [respostas, setRespostas] = useState({})
  const [sintese, setSintese] = useState('')
  const [engine, setEngine] = useState('')
  const [trabalhando, setTrabalhando] = useState(false)
  const [salvando, setSalvando] = useState(false)
  const [erroLocal, setErroLocal] = useState('')
  const abertoRef = useRef(false)
  const toast = useToast()

  useEffect(() => {
    abertoRef.current = aberto
  }, [aberto])

  useEffect(() => {
    let vivo = true
    const verificar = async () => {
      const agora = new Date()
      if (agora.getHours() < HORA_PADRAO) return
      if (abertoRef.current) return
      let ultimo = 0
      try {
        ultimo = Number(sessionStorage.getItem(CHAVE_ULTIMO) || 0)
      } catch {
        /* sem storage */
      }
      if (ultimo && Date.now() - ultimo < INTERVALO_MS) return
      try {
        const st = await getDayClosing()
        if (!vivo || st.closed) return
        if (new Date().getHours() < (st.startHour ?? HORA_PADRAO)) return
        try {
          sessionStorage.setItem(CHAVE_ULTIMO, String(Date.now()))
        } catch {
          /* sem storage */
        }
        setEstado(st)
        setPasso('doc')
        setErroLocal('')
        setAberto(true)
      } catch {
        /* API indisponível: tenta no próximo ciclo */
      }
    }
    verificar()
    const timer = setInterval(verificar, 30000)
    return () => {
      vivo = false
      clearInterval(timer)
    }
  }, [])

  const adiar = () => {
    try {
      sessionStorage.setItem(CHAVE_ULTIMO, String(Date.now()))
    } catch {
      /* sem storage */
    }
    setAberto(false)
  }

  const gerarPerguntas = async () => {
    if (!doc.trim() || trabalhando) return
    setTrabalhando(true)
    setErroLocal('')
    try {
      const d = await askDayClosingQuestions(doc)
      if (!d.questions?.length) {
        setErroLocal(t('Não foi possível gerar perguntas a partir deste texto.'))
        return
      }
      setPerguntas(d.questions)
      setRespostas({})
      setPasso('perguntas')
    } catch (e) {
      setErroLocal(apiError(e))
    } finally {
      setTrabalhando(false)
    }
  }

  const gerarSintese = async () => {
    if (trabalhando) return
    setTrabalhando(true)
    setErroLocal('')
    try {
      const answers = perguntas.map((p) => ({
        id: p.id,
        question: p.question,
        answer: (respostas[p.id] || '').trim(),
      }))
      const d = await summarizeDayClosing(doc, answers)
      setSintese(d.closing || '')
      setEngine(d.engine || '')
      setPasso('sintese')
    } catch (e) {
      setErroLocal(apiError(e))
    } finally {
      setTrabalhando(false)
    }
  }

  const confirmar = async () => {
    setSalvando(true)
    try {
      await closeDay({
        note: '',
        daily_doc: doc,
        questions: perguntas,
        answers: perguntas.map((p) => ({
          id: p.id,
          question: p.question,
          answer: (respostas[p.id] || '').trim(),
        })),
        closing: sintese,
        engine,
      })
      toast?.({ title: t('Dia encerrado. Bons descansos.'), tone: 'success' })
      setAberto(false)
    } catch (e) {
      toast?.({ title: apiError(e), tone: 'danger' })
    } finally {
      setSalvando(false)
    }
  }

  const indice = PASSOS.indexOf(passo)

  return (
    <Dialog
      open={aberto}
      onOpenChange={(v) => {
        if (!v) adiar()
      }}
      title={`${t('Encerrar o dia')} — ${tf('passo {n} de 3', { n: indice + 1 })}`}
      size="lg"
    >
      <div className="space-y-3">
        <p className="text-sm text-fg">
          {tf('Já passou das {hora}h. Cole o doc de daily, responda e encerre.', {
            hora: estado?.startHour ?? HORA_PADRAO,
          })}
        </p>

        {passo === 'doc' && (
          <>
            <Textarea
              rows={8}
              value={doc}
              onChange={(e) => setDoc(e.target.value)}
              placeholder={t('Cole aqui o doc de daily de hoje (o que foi feito)…')}
              autoFocus
            />
            {erroLocal && <p className="text-sm text-danger">{erroLocal}</p>}
            <div className="flex flex-wrap items-center justify-end gap-2">
              <Button variant="ghost" onClick={adiar} disabled={trabalhando}>
                {t('Continuar trabalhando')}
              </Button>
              <Button onClick={gerarPerguntas} loading={trabalhando} disabled={trabalhando || !doc.trim()}>
                {t('Gerar perguntas')}
              </Button>
            </div>
          </>
        )}

        {passo === 'perguntas' && (
          <>
            <div className="max-h-[50vh] space-y-3 overflow-y-auto">
              {perguntas.map((p) => (
                <div key={p.id} className="rounded-md border border-border p-2">
                  <p className="text-xs font-semibold uppercase tracking-wide text-fg-muted">{p.topic}</p>
                  <p className="mt-0.5 text-sm font-medium text-fg">{p.question}</p>
                  {p.hint && <p className="text-xs text-fg-muted">{p.hint}</p>}
                  <Textarea
                    rows={2}
                    value={respostas[p.id] || ''}
                    onChange={(e) => setRespostas((a) => ({ ...a, [p.id]: e.target.value }))}
                    placeholder={t('Sua resposta…')}
                    className="mt-1"
                  />
                </div>
              ))}
            </div>
            {erroLocal && <p className="text-sm text-danger">{erroLocal}</p>}
            <div className="flex flex-wrap items-center justify-end gap-2">
              <Button variant="ghost" onClick={() => setPasso('doc')} disabled={trabalhando}>
                {t('Voltar')}
              </Button>
              <Button variant="ghost" onClick={adiar} disabled={trabalhando}>
                {t('Continuar trabalhando')}
              </Button>
              <Button onClick={gerarSintese} loading={trabalhando} disabled={trabalhando}>
                {t('Gerar fechamento')}
              </Button>
            </div>
          </>
        )}

        {passo === 'sintese' && (
          <>
            <div className="max-h-[50vh] overflow-y-auto rounded-md border border-border bg-surface-2 p-3">
              <pre className="whitespace-pre-wrap text-sm text-fg">{sintese || t('Sem síntese.')}</pre>
            </div>
            {erroLocal && <p className="text-sm text-danger">{erroLocal}</p>}
            <div className="flex flex-wrap items-center justify-end gap-2">
              <Button variant="ghost" onClick={() => setPasso('perguntas')} disabled={salvando}>
                {t('Voltar')}
              </Button>
              <Button variant="ghost" onClick={adiar} disabled={salvando}>
                {t('Continuar trabalhando')}
              </Button>
              <Button onClick={confirmar} loading={salvando} disabled={salvando}>
                {t('Encerrar o dia')}
              </Button>
            </div>
          </>
        )}

        <p className="text-xs text-fg-muted">
          {t('Os lembretes voltam a cada 10 minutos enquanto o dia não for encerrado.')}
        </p>
      </div>
    </Dialog>
  )
}
