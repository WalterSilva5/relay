import { useEffect, useRef, useState } from 'react'
import { NavLink, useNavigate } from 'react-router-dom'
import Sidebar, { MAIN_AREAS } from './Sidebar.jsx'
import Topbar from './Topbar.jsx'
import CommandPalette from './CommandPalette.jsx'
import Icon from '../components/Icon.jsx'
import { t } from '../i18n'

function isTypingTarget(target) {
  const el = target
  if (!el || typeof el.tagName !== 'string') return false
  const tag = el.tagName
  if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return true
  if (el.isContentEditable) return true
  return Boolean(el.closest && el.closest('[contenteditable="true"]'))
}

function MobileArea({ to, label, icon }) {
  return (
    <NavLink
      to={to}
      title={t(label)}
      aria-label={t(label)}
      className={({ isActive }) =>
        `flex min-w-0 flex-1 flex-col items-center justify-center gap-0.5 py-1.5 transition
        ${isActive ? 'text-accent' : 'text-fg-muted hover:text-fg'}`
      }
    >
      <Icon name={icon} size={18} />
      <span className="max-w-full truncate px-0.5 text-[10px] leading-none">{t(label)}</span>
    </NavLink>
  )
}

// Estrutura do app: rail fixo (desktop) + topbar contextual + conteúdo +
// paleta de comandos. No mobile o menu vira gaveta e há uma barra inferior
// com as 5 áreas principais e a captura rápida de TODO. O rail é persistido.
export default function AppShell({ children }) {
  const nav = useNavigate()
  const [rail, setRail] = useState(() => {
    try { return localStorage.getItem('relay.sidebarRail') === '1' } catch { return false }
  })
  const [navOpen, setNavOpen] = useState(false)
  const [palette, setPalette] = useState(false)
  const gRef = useRef(0)

  useEffect(() => {
    try { localStorage.setItem('relay.sidebarRail', rail ? '1' : '0') } catch { /* modo privado */ }
  }, [rail])

  // Atalhos globais (ignorados quando o foco está em campo de texto).
  useEffect(() => {
    const onKey = (e) => {
      if (e.defaultPrevented) return
      if (isTypingTarget(e.target)) return
      const key = e.key.toLowerCase()

      if ((e.metaKey || e.ctrlKey) && key === 'k') {
        e.preventDefault()
        setPalette((v) => !v)
        return
      }
      if (e.metaKey || e.ctrlKey || e.altKey) return

      if (gRef.current) {
        const pendente = Date.now() - gRef.current <= 900
        gRef.current = 0
        if (pendente) {
          const destinos = {
            h: '/hoje',
            t: '/board',
            c: '/reviews',
            g: '/gestao',
            k: '/conhecimento',
          }
          const destino = destinos[key]
          if (destino) {
            e.preventDefault()
            nav(destino)
          }
          return
        }
      }

      if (key === 'g') {
        gRef.current = Date.now()
        return
      }
      if (key === '/') {
        e.preventDefault()
        setPalette(true)
        return
      }
      if (key === 'n') {
        e.preventDefault()
        window.dispatchEvent(new CustomEvent('relay:quick-todo'))
        return
      }
      if (key === 'r') {
        e.preventDefault()
        nav('/reunioes')
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [nav])

  const quickTodo = () => {
    window.dispatchEvent(new CustomEvent('relay:quick-todo'))
  }

  return (
    <div className="flex h-screen overflow-hidden text-fg">
      {/* desktop: rail fixo */}
      <div className="hidden md:flex">
        <Sidebar rail={rail} onToggleRail={() => setRail((v) => !v)} onNavigate={() => {}} />
      </div>

      {/* mobile: gaveta */}
      {navOpen && (
        <div className="fixed inset-0 z-50 md:hidden">
          <button
            type="button"
            aria-label={t('Fechar menu')}
            className="absolute inset-0 bg-fg/40 backdrop-blur-sm"
            onClick={() => setNavOpen(false)}
          />
          <div className="relative h-full shadow-lg">
            <Sidebar
              rail={false}
              onToggleRail={() => setNavOpen(false)}
              onNavigate={() => setNavOpen(false)}
            />
          </div>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <Topbar onOpenPalette={() => setPalette(true)} onOpenNav={() => setNavOpen(true)} />
        <main className="min-h-0 flex-1 overflow-x-hidden overflow-y-auto">
          <div className="app-container pt-6 pb-24 md:py-8">{children}</div>
        </main>
      </div>

      <CommandPalette open={palette} onOpenChange={setPalette} />

      {/* mobile: barra inferior fixa com as 5 áreas + captura rápida */}
      <nav
        aria-label={t('Navegação rápida')}
        className="fixed inset-x-0 bottom-0 z-40 border-t border-border bg-surface/95 backdrop-blur md:hidden"
      >
        <div className="flex items-stretch px-1">
          {MAIN_AREAS.slice(0, 3).map((item) => (
            <MobileArea key={item.to} to={item.to} label={item.label} icon={item.icon} />
          ))}
          <button
            type="button"
            onClick={quickTodo}
            title={t('Novo TODO (N)')}
            aria-label={t('Capturar novo TODO')}
            className="flex w-12 shrink-0 flex-col items-center justify-center gap-0.5 text-accent"
          >
            <span className="grid size-8 place-items-center rounded-full bg-accent text-accent-contrast shadow-sm">
              <Icon name="plus" size={16} strokeWidth={2} />
            </span>
            <span className="text-[10px] font-semibold leading-none">{t('Novo')}</span>
          </button>
          {MAIN_AREAS.slice(3).map((item) => (
            <MobileArea key={item.to} to={item.to} label={item.label} icon={item.icon} />
          ))}
        </div>
      </nav>
    </div>
  )
}
