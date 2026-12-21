import clsx from 'clsx'

// Cartão de notificação flutuante: superfície própria (tokens notify), barra
// colorida por tipo e rodapé de ações em grade (2 colunas; ação ímpar e a
// última ocupam a linha inteira) — nada de botões quebrando linha.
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
  actions = [],
}) {
  const t = TONES[tone] || TONES.info
  const lista = Array.isArray(actions) ? actions : []
  return (
    <section
      role="status"
      aria-live="polite"
      className="pointer-events-auto relative flex w-full flex-col overflow-hidden rounded-xl border border-notify-border bg-notify text-notify-fg shadow-lg"
    >
      <span aria-hidden="true" className={clsx('absolute inset-x-0 top-0 h-1', t.bar)} />

      <header className="flex items-start gap-2.5 px-3.5 pb-2.5 pt-4">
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
      </header>

      {children ? (
        <div className="flex min-w-0 flex-col gap-2 px-3.5 pb-3">{children}</div>
      ) : null}

      {lista.length > 0 ? (
        <footer className="grid grid-cols-2 gap-1.5 border-t border-notify-border/50 px-3.5 pb-3.5 pt-2.5">
          {lista.map((action, i) => {
            const wide = lista.length === 1 || (i === lista.length - 1 && lista.length % 2 === 1)
            return (
              <NotificationAction
                key={`${action.label}-${i}`}
                variant={action.variant}
                disabled={action.disabled}
                onClick={action.onClick}
                className={clsx('w-full min-w-0', wide && 'col-span-2')}
              >
                {action.label}
              </NotificationAction>
            )
          })}
        </footer>
      ) : null}
    </section>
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
