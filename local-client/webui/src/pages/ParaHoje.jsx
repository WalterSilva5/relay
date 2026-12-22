import { useEffect, useMemo, useState } from 'react'
import {
  addTodayItem, apiError, deleteTodayItem, getTodayItems, TODOS_REFRESH_EVENT, updateTodayItem,
} from '../api'
import { t, tf } from '../i18n'
import Icon from '../components/Icon.jsx'
import PriorityInput from '../components/PriorityInput.jsx'
import TodoDetailsDialog from '../components/TodoDetailsDialog.jsx'
import { priorityBorderClass, priorityCardClass } from '../todoVisual.js'
import {
  Badge, Button, Card, CardHeader, Checkbox, EmptyState, Input, PageHeader, Skeleton, Spinner, useToast,
} from '../ui'

function fmtDia(iso) {
  if (!iso) return ''
  const [a, m, d] = iso.slice(0, 10).split('-')
  return d && m && a ? `${d}/${m}/${a}` : iso
}

function hojeHora() {
  return new Date().toTimeString().slice(0, 5)
}

export default function ParaHoje({ embedded = false, onChange = null }) {
  const [dados, setDados] = useState(null)
  const [detalhesItem, setDetalhesItem] = useState(null)
  const [carregando, setCarregando] = useState(true)
  const [texto, setTexto] = useState('')
  const [hora, setHora] = useState('')
  const [erro, setErro] = useState('')
  const toast = useToast()
  const agora = useMemo(hojeHora, [dados])

  const load = () =>
    getTodayItems()
      .then((d) => {
        setDados(d)
        if (d) onChange?.()
      })
      .catch((e) => setErro(apiError(e)))
      .finally(() => setCarregando(false))

  useEffect(() => {
    load()
    const id = setInterval(load, 60000)
    const aoAtualizar = () => load()
    window.addEventListener(TODOS_REFRESH_EVENT, aoAtualizar)
    return () => {
      clearInterval(id)
      window.removeEventListener(TODOS_REFRESH_EVENT, aoAtualizar)
    }
  }, [])

  const adicionar = async () => {
    const valor = texto.trim()
    if (!valor) return
    try {
      await addTodayItem({ text: valor, time: hora || '' })
      setTexto('')
      setHora('')
      setErro('')
      load()
    } catch (e) {
      setErro(apiError(e))
    }
  }

  const alternar = async (item) => {
    try {
      await updateTodayItem(item.id, { done: !item.done })
      load()
    } catch (e) {
      setErro(apiError(e))
    }
  }

  const mudarHora = async (item, valor) => {
    try {
      await updateTodayItem(item.id, { time: valor })
      load()
    } catch (e) {
      setErro(apiError(e))
    }
  }

  const mudarPrioridade = async (item, numero) => {
    try {
      await updateTodayItem(item.id, { priorityNum: numero })
      load()
    } catch (e) {
      setErro(apiError(e))
    }
  }

  const remover = async (item) => {
    try {
      await deleteTodayItem(item.id)
      load()
    } catch (e) {
      setErro(apiError(e))
    }
  }

  const salvarDetalhes = async (texto) => {
    if (!detalhesItem) return
    await updateTodayItem(detalhesItem.id, { details: texto })
    load()
  }

  const trazer = async (item) => {
    try {
      await updateTodayItem(item.id, { date: dados.date })
      toast?.({ title: t('Item trazido para hoje.'), tone: 'success' })
      load()
    } catch (e) {
      setErro(apiError(e))
    }
  }

  const itens = dados?.items || []
  const abertos = itens.filter((i) => !i.done)
  const feitos = itens.filter((i) => i.done)
  const anteriores = dados?.pendingPrevious || []

  const linha = (item, feito = false) => {
    const atrasado = !feito && item.time && item.time <= agora
    return (
      <div
        key={item.id}
        className={`flex flex-wrap items-center gap-2 rounded-md border border-border px-2 py-1.5 ${priorityBorderClass(item.priorityNum)} ${priorityCardClass(item.priorityNum, feito)} ${atrasado ? 'ring-1 ring-warning/50' : ''}`}
      >
        <Checkbox checked={item.done} onCheckedChange={() => alternar(item)} label="" />
        {item.code && (
          <span
            className="shrink-0 font-mono text-xs text-fg-subtle"
            title={t('Código do TODO (use na API)')}
          >
            {item.code}
          </span>
        )}
        <PriorityInput
          value={item.priorityNum}
          className="w-14"
          onCommit={(numero) => mudarPrioridade(item, numero)}
        />
        <Input
          type="time"
          value={item.time || ''}
          onChange={(e) => mudarHora(item, e.target.value)}
          aria-label={t('Horário')}
          title={t('Horário (opcional)')}
          className="w-24"
        />
        <span className={`min-w-0 flex-1 truncate text-sm ${feito ? 'text-fg-muted line-through' : 'text-fg'}`}>
          {item.taskCode && <span className="mr-1 font-semibold">{item.taskCode}</span>}
          {item.text}
        </span>
        {item.details && (
          <p
            className="w-full break-words pl-7 text-xs text-fg-muted"
            title={item.details}
          >
            {item.details}
          </p>
        )}
        {item.source === 'manual' ? null : (
          <Badge variant="neutral" size="sm">
            {item.source === 'todo' ? 'TODO' : item.source === 'ontem' ? t('ontem') : item.source === 'pr' ? 'PR' : 'board'}
          </Badge>
        )}
        {atrasado && <Badge variant="warning" size="sm">{t('agora')}</Badge>}
        <Button
          variant="secondary"
          size="sm"
          onClick={() => setDetalhesItem(item)}
          title={t('Detalhes')}
        >
          <Icon name="edit" size={13} />
          {t('Detalhes')}
        </Button>
        <Button
          variant="danger"
          size="sm"
          iconOnly
          aria-label={t('Remover item')}
          title={t('Remover item')}
          onClick={() => remover(item)}
        >
          <Icon name="close" size={14} />
        </Button>
      </div>
    )
  }

  return (
    <div className="space-y-6">
      {!embedded && (
        <PageHeader
          title={t('Para Hoje')}
          description={dados ? tf('Plano do dia {data} — itens com horário lembram na hora marcada.', { data: fmtDia(dados.date) }) : t('Plano do dia com horários e lembretes.')}
          actions={dados ? (
            <div className="flex flex-wrap gap-2">
              <Badge variant="accent">{tf('{n} abertos', { n: dados.counts?.open ?? abertos.length })}</Badge>
              <Badge variant="success">{tf('{n} feitos', { n: dados.counts?.done ?? feitos.length })}</Badge>
            </div>
          ) : null}
        />
      )}
      {carregando && !dados && (
        <div
          className="flex flex-col items-center gap-3 rounded-xl border border-border bg-surface px-4 py-8 text-center"
          role="status"
          aria-live="polite"
        >
          <Spinner size="lg" label={t('Preparando o Para Hoje…')} />
          <p className="text-sm font-medium text-fg">{t('Preparando o Para Hoje…')}</p>
          <p className="text-xs text-fg-muted">{t('Carregando os itens de hoje e as pendências anteriores.')}</p>
          <div className="mt-1 w-full max-w-sm space-y-2">
            <Skeleton h="h-8" />
            <Skeleton h="h-8" />
            <Skeleton h="h-8" />
          </div>
        </div>
      )}
      {embedded && dados && (
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-sm text-fg-muted">
            {tf('Plano do dia {data} — itens com horário lembram na hora marcada.', { data: fmtDia(dados.date) })}
          </span>
          <Badge variant="accent">{tf('{n} abertos', { n: dados.counts?.open ?? abertos.length })}</Badge>
          <Badge variant="success">{tf('{n} feitos', { n: dados.counts?.done ?? feitos.length })}</Badge>
        </div>
      )}

      {erro && <div role="alert" className="rounded-md border border-danger/30 bg-danger-soft px-3 py-2 text-sm text-danger">{erro}</div>}

      <Card>
        <CardHeader title={t('Adicionar item')} description={t('O horário é opcional; com horário, o app lembra na hora marcada.')} />
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <Input
            value={texto}
            onChange={(e) => setTexto(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && adicionar()}
            placeholder={t('O que você precisa fazer hoje?')}
            aria-label={t('O que você precisa fazer hoje?')}
            className="min-w-48 flex-1"
          />
          <Input
            type="time"
            value={hora}
            onChange={(e) => setHora(e.target.value)}
            aria-label={t('Horário')}
            title={t('Horário (opcional)')}
            className="w-28"
          />
          <Button onClick={adicionar} disabled={!texto.trim()}>{t('Adicionar')}</Button>
        </div>
        <p className="mt-2 text-xs text-fg-muted">
          {t('Atalho: no board, o plano do dia é montado no diálogo da primeira abertura do dia.')}
        </p>
      </Card>

      {anteriores.length > 0 && (
        <Card>
          <CardHeader
            title={tf('Pendências de dias anteriores ({n})', { n: anteriores.length })}
            description={t('Itens que ficaram em aberto. Traga para hoje ou remova.')}
          />
          <div className="mt-3 space-y-1.5">
            {anteriores.map((item) => (
              <div key={item.id} className="flex flex-wrap items-center gap-2 rounded-md border border-border px-2 py-1.5">
                <span className="w-24 text-xs tabular-nums text-fg-muted">{fmtDia(item.date)}</span>
                <span className="min-w-0 flex-1 truncate text-sm text-fg">{item.text}</span>
                <Button variant="secondary" size="sm" onClick={() => trazer(item)}>{t('Trazer para hoje')}</Button>
                <Button variant="ghost" size="sm" onClick={() => remover(item)}>{t('Remover')}</Button>
              </div>
            ))}
          </div>
        </Card>
      )}

      <Card>
        <CardHeader title={t('Itens de hoje')} description={t('Ordenados por horário; sem horário ficam no fim.')} />
        {!dados ? (
          <div className="mt-3 space-y-2" role="status" aria-live="polite">
            <Skeleton h="h-8" />
            <Skeleton h="h-8" />
          </div>
        ) : abertos.length === 0 && feitos.length === 0 ? (
          <EmptyState
            icon={<Icon name="calendar" size={20} />}
            title={t('Nada para hoje ainda.')}
            description={t('Adicione um item acima ou abra o board do projeto para montar o plano do dia.')}
          />
        ) : (
          <div className="mt-3 space-y-3">
            {abertos.length > 0 && <div className="space-y-1.5">{abertos.map((i) => linha(i))}</div>}
            {feitos.length > 0 && (
              <div className="space-y-1.5">
                <p className="text-xs font-semibold uppercase tracking-wide text-fg-muted">{t('Feitos')}</p>
                {feitos.map((i) => linha(i, true))}
              </div>
            )}
          </div>
        )}
      </Card>

      <TodoDetailsDialog
        open={Boolean(detalhesItem)}
        onOpenChange={(v) => { if (!v) setDetalhesItem(null) }}
        todo={detalhesItem}
        onSave={salvarDetalhes}
      />
    </div>
  )
}
