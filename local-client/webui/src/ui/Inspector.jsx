import * as DialogPrimitive from '@radix-ui/react-dialog'
import clsx from 'clsx'

// Painel lateral direito sobre o Radix Dialog: o board/lista continua visível
// atrás, o foco fica preso no painel e fecha por Esc/click fora. O título vira
// o nome acessível e a descrição é ligada ao aria-describedby pelo Radix.
const SIZES = {
  sm: 'sm:max-w-md',
  md: 'sm:max-w-xl',
  lg: 'sm:max-w-2xl',
  xl: 'sm:max-w-4xl',
}

function CloseIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className="h-4 w-4"
    >
      <path d="M6 6l12 12M18 6 6 18" />
    </svg>
  )
}

export function Inspector({
  open,
  onOpenChange,
  title,
  description,
  children,
  footer,
  size = 'md',
  className,
}) {
  return (
    <DialogPrimitive.Root open={open} onOpenChange={onOpenChange}>
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="fixed inset-0 z-50 bg-fg/20" />

        <DialogPrimitive.Content
          aria-label={title ? undefined : 'Painel lateral'}
          className={clsx(
            'fixed inset-y-0 right-0 z-50 flex h-full w-full flex-col overflow-y-auto border-l border-border bg-elevated shadow-lg',
            SIZES[size] || SIZES.md,
            className,
          )}
        >
          <div className="sticky top-0 z-10 flex items-start justify-between gap-3 border-b border-border bg-elevated px-5 py-4">
            <div className="flex min-w-0 flex-col gap-1">
              {title ? (
                <DialogPrimitive.Title className="break-words text-lg font-semibold tracking-tight text-fg">
                  {title}
                </DialogPrimitive.Title>
              ) : null}
              {description ? (
                <DialogPrimitive.Description className="break-words text-sm text-fg-muted">
                  {description}
                </DialogPrimitive.Description>
              ) : null}
            </div>

            <DialogPrimitive.Close
              aria-label="Fechar"
              className="inline-flex h-control-sm w-control-sm shrink-0 items-center justify-center rounded-md text-fg-muted transition-colors hover:bg-surface-2 hover:text-fg"
            >
              <CloseIcon />
            </DialogPrimitive.Close>
          </div>

          {children ? (
            <div className="min-w-0 flex-1 px-5 py-4 text-sm text-fg">{children}</div>
          ) : null}

          {footer ? (
            <div className="sticky bottom-0 z-10 flex flex-wrap items-center justify-end gap-2 border-t border-border bg-elevated px-5 py-3">
              {footer}
            </div>
          ) : null}
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  )
}
