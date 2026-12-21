import { forwardRef } from 'react'
import clsx from 'clsx'
import { useField } from './Field'
import { splitWidthClasses } from './utils.js'

const HEIGHTS = {
  sm: 'h-control-sm',
  md: 'h-control',
  lg: 'h-control-lg',
}

// Tons semânticos opcionais (ex.: input de entrega por proximidade da data).
// Quando informado, o tom substitui as cores padrão de borda/fundo/texto.
const TONES = {
  danger: 'border-danger bg-danger-soft/50 text-danger hover:border-danger focus-visible:border-danger focus-visible:ring-danger/25',
  warning: 'border-warning bg-warning-soft/50 text-warning hover:border-warning focus-visible:border-warning focus-visible:ring-warning/25',
  info: 'border-info bg-info-soft/50 text-info hover:border-info focus-visible:border-info focus-visible:ring-info/25',
}

/**
 * Campo de texto de uma linha. Herda rótulo/erro do `Field` quando usado
 * dentro dele; `leadingIcon` e `trailing` são posicionados sobre o campo.
 */
export const Input = forwardRef(function Input(
  {
    invalid,
    tone,
    leadingIcon,
    trailing,
    size = 'md',
    className,
    id,
    disabled,
    type = 'text',
    ...props
  },
  ref,
) {
  const field = useField()
  const isInvalid = invalid ?? field?.invalid ?? false
  const toneClass = TONES[tone] || null
  const inputId = id ?? field?.id
  const { widths, rest } = splitWidthClasses(className)

  const input = (
    <input
      {...props}
      ref={ref}
      id={inputId}
      type={type}
      disabled={disabled}
      aria-invalid={isInvalid || undefined}
      aria-describedby={props['aria-describedby'] ?? field?.describedBy}
      aria-required={props['aria-required'] ?? (field?.required || undefined)}
      className={clsx(
        'w-full rounded-md border text-base shadow-xs transition-colors',
        'placeholder:text-fg-subtle',
        'focus-visible:outline-none focus-visible:ring-2',
        'disabled:cursor-not-allowed disabled:bg-surface-2 disabled:text-fg-subtle disabled:opacity-60',
        toneClass
          ? toneClass
          : clsx(
              'bg-surface text-fg hover:border-border-strong focus-visible:border-accent focus-visible:ring-accent/25',
              isInvalid
                ? 'border-danger focus-visible:border-danger focus-visible:ring-danger/25'
                : 'border-border',
            ),
        HEIGHTS[size] || HEIGHTS.md,
        'px-3',
        leadingIcon && 'pl-8',
        trailing && 'pr-8',
        rest,
      )}
    />
  )

  if (!leadingIcon && !trailing) {
    return <div className={clsx(widths.length ? widths : 'w-full')}>{input}</div>
  }

  return (
    <div className={clsx('relative flex items-center', widths.length ? widths : 'w-full')}>
      {leadingIcon && (
        <span className="pointer-events-none absolute left-2.5 flex items-center text-fg-subtle">
          {leadingIcon}
        </span>
      )}
      {input}
      {trailing && (
        <span className="absolute inset-y-0 right-1.5 flex items-center">{trailing}</span>
      )}
    </div>
  )
})
