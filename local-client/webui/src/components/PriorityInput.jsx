import { useEffect, useState } from 'react'
import { t } from '../i18n'
import { Input } from '../ui'
import { priorityTone } from '../todoVisual.js'

// Campo numérico de prioridade (1 = mais alta). O mesmo número pode ser usado
// em vários TODOs. Salva ao sair do campo ou pressionar Enter; Esc restaura.
export default function PriorityInput({ value, onCommit, className = 'w-16' }) {
  const [texto, setTexto] = useState(String(value ?? ''))

  useEffect(() => {
    setTexto(String(value ?? ''))
  }, [value])

  const commit = () => {
    const numero = parseInt(texto, 10)
    if (!Number.isFinite(numero) || numero < 1) {
      setTexto(String(value ?? ''))
      return
    }
    if (numero !== Number(value)) onCommit(numero)
  }

  return (
    <Input
      size="sm"
      type="number"
      tone={priorityTone(value)}
      min={1}
      step={1}
      inputMode="numeric"
      className={className}
      value={texto}
      onChange={(e) => setTexto(e.target.value)}
      onBlur={commit}
      onKeyDown={(e) => {
        if (e.key === 'Enter') e.currentTarget.blur()
        if (e.key === 'Escape') {
          setTexto(String(value ?? ''))
          e.currentTarget.blur()
        }
      }}
      aria-label={t('Prioridade (número)')}
      title={t('Prioridade (número) — menor vem primeiro; pode repetir')}
    />
  )
}
