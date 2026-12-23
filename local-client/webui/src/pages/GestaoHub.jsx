import { useSearchParams } from 'react-router-dom'
import { t } from '../i18n'
import { PageHeader, Tabs } from '../ui'
import Reviews from './Reviews.jsx'
import UmAUm from './UmAUm.jsx'

// Gestão reúne o acompanhamento de pessoas: reviews semanais e conversas 1:1.
export default function GestaoHub() {
  const [searchParams, setSearchParams] = useSearchParams()
  const tab = searchParams.get('tab') === '1a1' ? '1a1' : 'reviews'

  const changeTab = (valor) => {
    if (valor === '1a1') setSearchParams({ tab: '1a1' }, { replace: true })
    else setSearchParams({}, { replace: true })
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title={t('Gestão')}
        description={t('Reviews por pessoa e conversas 1:1 — acompanhamento e desenvolvimento do time.')}
      />
      <Tabs
        tabs={[
          { value: 'reviews', label: t('Reviews') },
          { value: '1a1', label: t('1:1') },
        ]}
        value={tab}
        onValueChange={changeTab}
        ariaLabel={t('Telas de gestão')}
      />
      {tab === '1a1' ? <UmAUm embedded /> : <Reviews embedded />}
    </div>
  )
}
