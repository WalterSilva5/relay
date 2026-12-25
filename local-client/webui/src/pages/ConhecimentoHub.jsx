import { useSearchParams } from 'react-router-dom'
import { t } from '../i18n'
import Icon from '../components/Icon'
import { PageHeader, Tabs } from '../ui'
import Base from './Base.jsx'
import Memoria from './Memoria.jsx'
import Biblioteca from './Biblioteca.jsx'
import Estudos from './Estudos.jsx'
import Skills from './Skills.jsx'
import Guia from './Guia.jsx'
import Ingles from './Ingles.jsx'
import Traducao from './Traducao.jsx'

// Conhecimento reúne base, memória, biblioteca, estudos, skills, guia, idiomas e tradução.
const ABAS = [
  { value: 'base', label: 'Base', icon: 'book', Component: Base },
  { value: 'memoria', label: 'Memória', icon: 'brain', Component: Memoria },
  { value: 'biblioteca', label: 'Biblioteca', icon: 'folder', Component: Biblioteca },
  { value: 'estudos', label: 'Estudos', icon: 'layers', Component: Estudos },
  { value: 'skills', label: 'Skills', icon: 'sparkles', Component: Skills },
  { value: 'guia', label: 'Guia', icon: 'clipboard', Component: Guia },
  { value: 'ingles', label: 'Inglês', icon: 'globe', Component: Ingles },
  { value: 'traducao', label: 'Tradução', icon: 'chat', Component: Traducao },
]

const VALIDAS = new Set(ABAS.map((a) => a.value))

export default function ConhecimentoHub() {
  const [searchParams, setSearchParams] = useSearchParams()
  const rawTab = searchParams.get('tab')
  const tab = VALIDAS.has(rawTab) ? rawTab : 'base'

  const changeTab = (valor) => {
    if (valor === 'base') setSearchParams({}, { replace: true })
    else setSearchParams({ tab: valor }, { replace: true })
  }

  const ativa = ABAS.find((a) => a.value === tab) || ABAS[0]
  const Componente = ativa.Component

  return (
    <div className="space-y-6">
      <PageHeader
        title={t('Conhecimento')}
        description={t('Base de conhecimento, memória, biblioteca, estudos, skills, guia, idiomas e tradução.')}
      />
      <Tabs
        tabs={ABAS.map((a) => ({
          value: a.value,
          label: t(a.label),
          icon: <Icon name={a.icon} size={14} />,
        }))}
        value={tab}
        onValueChange={changeTab}
        ariaLabel={t('Seções de conhecimento')}
      />
      <Componente embedded />
    </div>
  )
}
