import * as DropdownMenuPrimitive from '@radix-ui/react-dropdown-menu'
import clsx from 'clsx'

// Menu contextual sobre o Radix DropdownMenu: foco preso, teclado, portal e
// submenus acessíveis prontos. Usado nas ações dos cards do kanban.
export const DropdownMenu = DropdownMenuPrimitive.Root
export const DropdownMenuTrigger = DropdownMenuPrimitive.Trigger

export function DropdownMenuContent({ children, align = 'end', sideOffset = 4, className }) {
  return (
    <DropdownMenuPrimitive.Portal>
      <DropdownMenuPrimitive.Content
        align={align}
        sideOffset={sideOffset}
        className={clsx(
          'z-[70] min-w-48 overflow-hidden rounded-md border border-border bg-elevated p-1 text-fg shadow-lg',
          className,
        )}
      >
        {children}
      </DropdownMenuPrimitive.Content>
    </DropdownMenuPrimitive.Portal>
  )
}

export function DropdownMenuLabel({ children, className }) {
  return (
    <DropdownMenuPrimitive.Label className={clsx('px-2 py-1.5 font-mono text-xs font-semibold uppercase tracking-wide text-fg-subtle', className)}>
      {children}
    </DropdownMenuPrimitive.Label>
  )
}

export function DropdownMenuItem({ children, danger = false, className, ...props }) {
  return (
    <DropdownMenuPrimitive.Item
      {...props}
      className={clsx(
        'flex cursor-default select-none items-center gap-2 rounded-sm px-2 py-1.5 text-sm outline-none transition-colors',
        'data-[highlighted]:bg-accent-soft data-[highlighted]:text-accent',
        'data-[disabled]:pointer-events-none data-[disabled]:opacity-50',
        danger && 'text-danger data-[highlighted]:bg-danger-soft data-[highlighted]:text-danger',
        className,
      )}
    >
      {children}
    </DropdownMenuPrimitive.Item>
  )
}

export function DropdownMenuSeparator({ className }) {
  return <DropdownMenuPrimitive.Separator className={clsx('my-1 h-px bg-border', className)} />
}

export function DropdownMenuSub({ children }) {
  return <DropdownMenuPrimitive.Sub>{children}</DropdownMenuPrimitive.Sub>
}

export function DropdownMenuSubTrigger({ children, className, ...props }) {
  return (
    <DropdownMenuPrimitive.SubTrigger
      {...props}
      className={clsx(
        'flex cursor-default select-none items-center gap-2 rounded-sm px-2 py-1.5 text-sm outline-none transition-colors',
        'data-[highlighted]:bg-accent-soft data-[highlighted]:text-accent data-[state=open]:bg-accent-soft data-[state=open]:text-accent',
        className,
      )}
    >
      {children}
      <span aria-hidden="true" className="ml-auto text-xs text-fg-subtle">›</span>
    </DropdownMenuPrimitive.SubTrigger>
  )
}

export function DropdownMenuSubContent({ children, className }) {
  return (
    <DropdownMenuPrimitive.Portal>
      <DropdownMenuPrimitive.SubContent
        sideOffset={6}
        className={clsx(
          'z-[80] max-h-72 min-w-48 overflow-y-auto rounded-md border border-border bg-elevated p-1 text-fg shadow-lg',
          className,
        )}
      >
        {children}
      </DropdownMenuPrimitive.SubContent>
    </DropdownMenuPrimitive.Portal>
  )
}
