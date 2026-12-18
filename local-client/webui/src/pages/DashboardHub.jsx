import { useSearchParams } from 'react-router-dom'
import { t } from '../i18n'
import { PageHeader, Tabs } from '../ui'
import Dashboard from './Dashboard.jsx'
import Metricas from './Metricas.jsx'

// Dashboard reúne a visão geral do workspace e as métricas agregadas.
export default function DashboardHub() {
  const [searchParams, setSearchParams] = useSearchParams()
  const tab = searchParams.get('tab') === 'metricas' ? 'metricas' : 'visao'

  return (
    <div className="space-y-6">
      <PageHeader
        title={t('Dashboard')}
        description={t('Visão geral e métricas do workspace ativo.')}
      />
      <Tabs
        tabs={[
          { value: 'visao', label: t('Visão geral') },
          { value: 'metricas', label: t('Métricas do workspace') },
        ]}
        value={tab}
        onValueChange={(valor) => setSearchParams(valor === 'metricas' ? { tab: 'metricas' } : {}, { replace: true })}
        ariaLabel={t('Visões do dashboard')}
      />
      {tab === 'metricas' ? <Metricas embedded /> : <Dashboard embedded />}
    </div>
  )
}
