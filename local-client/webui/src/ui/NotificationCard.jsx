import clsx from 'clsx'

// Cartão de notificação flutuante: superfície própria (tokens notify), barra
// colorida por tipo e ações escuras/claras de alto contraste — visualmente
// distinto dos cards comuns do app (que usam surface/elevated).
const TONES = {
  accent: { bar: 'bg-accent', ring: 'ring-accent/60' },
  warning: { bar: 'bg-warning', ring: 'ring-warning/60' },
  info: { bar: 'bg-info', ring: 'ring-info/60' },
  danger: { bar: 'bg-danger', ring: 'ring-danger/60' },
}

export function NotificationCard({
  tone = 'info',
  icon,
  title,
  subtitle,
  onClose,
  closeLabel = 'Dispensar',
  children,
  actions,
}) {
  const t = TONES[tone] || TONES.info
  return (
    <div
      role="status"
      className="pointer-events-auto relative flex w-full flex-col gap-2.5 overflow-hidden rounded-xl border border-notify-border bg-notify p-3.5 pt-4 text-notify-fg shadow-lg"
    >
      <span aria-hidden="true" className={clsx('absolute inset-x-0 top-0 h-1', t.bar)} />
      <div className="flex items-start gap-2.5">
        <span
          aria-hidden="true"
          className={clsx(
            'grid size-8 shrink-0 place-items-center rounded-lg bg-notify-2 text-notify-fg ring-1',
            t.ring,
          )}
        >
          {icon}
        </span>
        <div className="min-w-0 flex-1">
          <p className="text-sm font-semibold leading-snug text-notify-fg">{title}</p>
          {subtitle ? <p className="text-xs text-notify-muted">{subtitle}</p> : null}
        </div>
        {onClose ? (
          <button
            type="button"
            aria-label={closeLabel}
            title={closeLabel}
            onClick={onClose}
            className="-mr-1 -mt-1 grid size-7 shrink-0 place-items-center rounded-md text-notify-muted transition hover:bg-notify-2 hover:text-notify-fg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-notify-fg/40"
          >
            <svg viewBox="0 0 24 24" className="size-3.5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
              <path d="M6 6l12 12M18 6 6 18" />
            </svg>
          </button>
        ) : null}
      </div>
      {children}
      {actions ? <div className="flex flex-wrap items-center justify-end gap-1.5">{actions}</div> : null}
    </div>
  )
}

const ACTION_VARIANTS = {
  primary: 'border-transparent bg-notify-fg text-notify hover:bg-notify-fg/90',
  secondary: 'border-notify-border bg-notify-2 text-notify-fg hover:border-notify-fg/50',
  ghost: 'border-transparent bg-transparent text-notify-muted hover:bg-notify-2 hover:text-notify-fg',
}

export function NotificationAction({
  variant = 'ghost',
  size = 'sm',
  onClick,
  disabled = false,
  children,
  className,
  ...props
}) {
  return (
    <button
      type="button"
      disabled={disabled}
      onClick={onClick}
      className={clsx(
        'inline-flex items-center justify-center whitespace-nowrap rounded-md border font-medium transition-colors',
        'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-notify-fg/40',
        'disabled:pointer-events-none disabled:opacity-50',
        size === 'sm' ? 'h-control-sm px-2.5 text-sm' : 'h-control px-3 text-base',
        ACTION_VARIANTS[variant] || ACTION_VARIANTS.ghost,
        className,
      )}
      {...props}
    >
      {children}
    </button>
  )
}
