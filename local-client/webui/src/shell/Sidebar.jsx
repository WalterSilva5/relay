import { useEffect, useState } from 'react'
import { NavLink } from 'react-router-dom'
import Icon from '../components/Icon.jsx'
import DayTimer from './DayTimer.jsx'
import { getLiveStatus, getTodosSummary, TODOS_CHANGED_EVENT, TODOS_REFRESH_EVENT } from '../api'
import { t } from '../i18n'

const GROUPS = [
  {
    label: 'Trabalho',
    items: [
      ['/board', 'Board', 'board'],
      ['/dashboard', 'Dashboard', 'dashboard'],
      ['/todos', 'TODOs', 'check'],
      ['/projetos', 'Projetos', 'folder'],
      ['/goals', 'Goals', 'target'],
      ['/time', 'Time', 'users'],
      ['/gestao', 'Gestão', 'users'],
      ['/calendario', 'Calendário', 'calendar'],
    ],
  },
  {
    label: 'Registro',
    items: [
      ['/reviews', 'Reviews de código', 'clipboard'],
      ['/assistente', 'Assistente', 'sparkles'],
    ],
  },
  {
    label: 'Conhecimento',
    items: [
      ['/base', 'Base', 'brain'],
      ['/memoria', 'Memória', 'brain'],
      ['/biblioteca', 'Biblioteca', 'briefcase'],
      ['/estudos', 'Estudos', 'book'],
      ['/skills', 'Skills', 'sparkles'],
      ['/guia', 'Guia', 'book'],
      ['/ingles', 'Inglês', 'globe'],
    ],
  },
  {
    label: 'Ferramentas',
    items: [
      ['/ferramentas', 'Ferramentas', 'briefcase'],
      ['/configuracoes', 'Configurações', 'settings'],
    ],
  },
]

// Item de navegação: alvo de 32px, hover com contorno e ativo com fundo cheio.
function NavItem({ to, label, icon, rail, badge, onClick }) {
  return (
    <NavLink
      to={to}
      onClick={onClick}
      title={rail ? label : undefined}
      className={({ isActive }) =>
        [
          'group relative flex h-9 items-center gap-2.5 rounded-md border border-transparent px-2 text-base font-medium transition',
          rail ? 'justify-center px-0' : '',
          isActive
            ? 'border-accent bg-accent font-bold text-accent-contrast shadow-sm'
            : 'text-fg-muted hover:bg-surface-2 hover:text-fg',
        ].join(' ')
      }
    >
      {({ isActive }) => (
        <>
          <span className={isActive ? 'text-accent-contrast' : 'text-fg-subtle group-hover:text-fg-muted'}>
            <Icon name={icon} size={17} />
          </span>
          {!rail && <span className="flex-1 truncate">{t(label)}</span>}
          {!rail && badge > 0 && (
            <span className="rounded-full bg-danger-soft px-1.5 text-[10px] font-bold text-danger">{badge}</span>
          )}
        </>
      )}
    </NavLink>
  )
}

export default function Sidebar({ rail, onToggleRail, onNavigate, children }) {
  const [pending, setPending] = useState(0)
  const [gravando, setGravando] = useState(false)

  useEffect(() => {
    const atualizar = () =>
      getTodosSummary().then((s) => setPending(s?.pending || 0)).catch(() => {})
    atualizar()
    const id = setInterval(atualizar, 60000)
    window.addEventListener(TODOS_CHANGED_EVENT, atualizar)
    window.addEventListener(TODOS_REFRESH_EVENT, atualizar)
    window.addEventListener('focus', atualizar)
    return () => {
      clearInterval(id)
      window.removeEventListener(TODOS_CHANGED_EVENT, atualizar)
      window.removeEventListener(TODOS_REFRESH_EVENT, atualizar)
      window.removeEventListener('focus', atualizar)
    }
  }, [])

  // Estado da gravação ao vivo: o item Reuniões só fica vermelho enquanto há
  // reunião em andamento (inclusive se iniciada por atalho/tray).
  useEffect(() => {
    const atualizar = () =>
      getLiveStatus().then((s) => setGravando(Boolean(s?.recording))).catch(() => {})
    atualizar()
    const id = setInterval(atualizar, 5000)
    window.addEventListener('relay:recording-changed', atualizar)
    return () => {
      clearInterval(id)
      window.removeEventListener('relay:recording-changed', atualizar)
    }
  }, [])

  return (
    <aside
      className={`flex h-full shrink-0 flex-col border-r border-border bg-sidebar transition-[width] duration-200
        ${rail ? 'w-16' : 'w-[264px]'}`}
    >
      {/* marca + recolher */}
      <div className={`flex items-center gap-2.5 pb-3 pt-4 ${rail ? 'justify-center px-2' : 'px-4'}`}>
        <img
          src="/icon-192.png"
          alt="Relay"
          width={32}
          height={32}
          className="size-8 shrink-0 rounded-md bg-white object-cover shadow-sm"
        />
        {!rail && (
          <span className="min-w-0 flex-1">
            <span className="block text-md font-semibold leading-tight tracking-tight text-fg">Relay</span>
            <span className="block text-xs text-fg-muted">{t('Central de trabalho')}</span>
          </span>
        )}
        <button
          type="button"
          onClick={onToggleRail}
          title={rail ? t('Expandir menu') : t('Recolher menu')}
          aria-label={rail ? t('Expandir menu') : t('Recolher menu')}
          className="grid size-7 shrink-0 place-items-center rounded-sm border border-border bg-surface text-fg-muted shadow-xs transition hover:border-accent hover:text-accent"
        >
          <Icon name="panel" size={14} />
        </button>
      </div>

      {/* seletores de workspace/projeto */}
      {!rail && children}

      <nav className="mt-3 flex-1 space-y-1 overflow-y-auto px-2 pb-3">
        {/* Reuniões é a função mais importante do app: item fixo no topo,
            fora dos grupos, sempre visível. */}
        <NavLink
          to="/reunioes"
          onClick={onNavigate}
          title={rail ? t('Reuniões') : gravando ? t('Reuniões — gravação em andamento') : t('Reuniões — gravar, transcrever e analisar')}
          className={({ isActive }) => {
            if (gravando) {
              return [
                'group flex h-10 items-center gap-2.5 rounded-md border border-danger bg-danger px-2.5 text-base font-bold text-danger-contrast shadow-[0_0_24px_rgba(239,68,68,0.5)] transition hover:brightness-110',
                rail ? 'justify-center px-0' : '',
                isActive ? 'ring-2 ring-white/70' : '',
              ].join(' ')
            }
            return [
              'group flex h-10 items-center gap-2.5 rounded-md border border-info bg-info-soft px-2.5 text-base font-bold text-info shadow-xs transition hover:border-info hover:bg-info-soft/80',
              rail ? 'justify-center px-0' : '',
              isActive ? 'ring-2 ring-info/30' : '',
            ].join(' ')
          }}
        >
          <span aria-hidden="true" className={gravando ? 'animate-pulse' : undefined}>
            <Icon name="mic" size={18} strokeWidth={2} />
          </span>
          {!rail && <span className="flex-1 truncate">{t('Reuniões')}</span>}
        </NavLink>
        {GROUPS.map((g) => (
          <div key={g.label} className="pt-2 first:pt-0">
            {!rail && (
              <div className="px-2 pb-1 text-[10px] font-bold uppercase tracking-widest text-fg-subtle">
                {t(g.label)}
              </div>
            )}
            {rail && <div className="mx-auto mb-1 h-px w-6 bg-border" aria-hidden />}
            {g.items.map(([to, label, icon]) => (
              <NavItem
                key={to}
                to={to}
                label={label}
                icon={icon}
                rail={rail}
                badge={to === '/todos' ? pending : 0}
                onClick={onNavigate}
              />
            ))}
          </div>
        ))}

        <div className="pt-2">
          {!rail && (
            <div className="px-2 pb-1 text-[10px] font-bold uppercase tracking-widest text-fg-subtle">
              {t('Desktop')}
            </div>
          )}
          <a
            href="relay://vault"
            title={t('Cofre KeePass no desktop')}
            className={`group flex h-9 items-center gap-2.5 rounded-md border border-transparent px-2 text-base font-medium text-fg-muted transition hover:bg-surface-2 hover:text-fg ${rail ? 'justify-center px-0' : ''}`}
          >
            <span className="text-fg-subtle group-hover:text-fg-muted"><Icon name="lock" size={17} /></span>
            {!rail && (
              <>
                <span className="flex-1 truncate">{t('Senhas')}</span>
                <Icon name="external" size={12} className="opacity-60" />
              </>
            )}
          </a>
        </div>
      </nav>

      {/* Relógio diário: persiste entre páginas, acompanha a meta do Calendário. */}
      <div className={rail ? 'px-2 pb-3' : 'px-2 pb-3'}>
        <DayTimer rail={rail} />
      </div>
    </aside>
  )
}
