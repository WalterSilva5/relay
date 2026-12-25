import { useEffect, useState } from 'react'
import { apiError } from '../api'
import { t, tf } from '../i18n'
import { Button, Field, Inspector, Textarea } from '../ui'

// Edição dos detalhes livres de um TODO (contexto, critérios, links…).
export default function TodoDetailsDialog({ open, onOpenChange, todo, onSave }) {
  const [texto, setTexto] = useState('')
  const [salvando, setSalvando] = useState(false)
  const [erro, setErro] = useState('')

  useEffect(() => {
    if (open) {
      setTexto(todo?.details || '')
      setErro('')
    }
  }, [open, todo])

  const salvar = async () => {
    if (!todo || salvando) return
    setSalvando(true)
    setErro('')
    try {
      await onSave(texto)
      onOpenChange?.(false)
    } catch (e) {
      setErro(apiError(e))
    } finally {
      setSalvando(false)
    }
  }

  const codigo = todo?.code || (todo ? `#${todo.id}` : '')

  return (
    <Inspector
      open={open}
      onOpenChange={(v) => { if (!v && !salvando) onOpenChange?.(false) }}
      title={tf('Detalhes — {codigo}', { codigo })}
      description={todo?.text || ''}
      size="md"
      footer={(
        <>
          <Button variant="secondary" onClick={() => onOpenChange?.(false)} disabled={salvando}>
            {t('Cancelar')}
          </Button>
          <Button onClick={salvar} loading={salvando} disabled={salvando}>
            {t('Salvar detalhes')}
          </Button>
        </>
      )}
    >
      <Field label={t('Detalhes')} hint={t('Contexto, critérios, links, próximos passos…')}>
        <Textarea
          rows={8}
          value={texto}
          onChange={(e) => setTexto(e.target.value)}
          placeholder={t('Contexto, critérios, links, próximos passos…')}
        />
      </Field>
      {erro && (
        <div role="alert" className="rounded-md border border-danger/30 bg-danger-soft px-3 py-2 text-sm text-danger">
          {erro}
        </div>
      )}
    </Inspector>
  )
}
