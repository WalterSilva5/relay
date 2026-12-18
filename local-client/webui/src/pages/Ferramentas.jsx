import { Link } from 'react-router-dom'
import { Card, PageHeader } from '../ui'
import { t } from '../i18n'
import Icon from '../components/Icon.jsx'

const ITEMS = [
  ['/api-tester', 'activity', 'Testador de API', 'Monte, execute e salve requisições HTTP'],
  ['/techlinks', 'external', 'TechLinks', 'Atalhos de sites de tecnologia'],
  ['/labels', 'target', 'Labels', 'Organize tarefas com labels coloridas'],
  ['/traducao', 'globe', 'Tradução', 'Traduza texto entre idiomas (estilo Google Tradutor)'],
]

// Hub de atalhos: o cartão inteiro é um link do router (teclado, foco e nova aba).
export default function Ferramentas() {
  return (
    <div className="space-y-6">
      <PageHeader
        title={t('Ferramentas')}
        description={t('Utilitários do workspace — clique para abrir.')}
      />

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {ITEMS.map(([to, icon, label, desc]) => (
          <Card key={to} padding="sm" className="transition-colors hover:border-accent">
            <Link to={to} className="flex h-full flex-col gap-3">
              <span
                aria-hidden="true"
                className="grid h-control-lg w-control-lg place-items-center rounded-md bg-accent-soft text-accent"
              >
                <Icon name={icon} size={20} />
              </span>
              <div className="min-w-0">
                <h2 className="text-md font-semibold text-fg">{t(label)}</h2>
                <p className="mt-1 text-sm text-fg-muted">{t(desc)}</p>
              </div>
            </Link>
          </Card>
        ))}
      </div>
    </div>
  )
}
