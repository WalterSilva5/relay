import { useSearchParams } from 'react-router-dom'
import { t } from '../i18n'
import { PageHeader, Tabs } from '../ui'
import Time from './Time.jsx'
import Reviews from './Reviews.jsx'
import UmAUm from './UmAUm.jsx'

// Gestão reúne o acompanhamento de pessoas: reviews por pessoa, conversas 1:1 e time.
export default function GestaoHub() {
  const [searchParams, setSearchParams] = useSearchParams()
  const rawTab = searchParams.get('tab')
  const tab = rawTab === '1a1' ? '1a1' : rawTab === 'time' ? 'time' : 'reviews'

  const changeTab = (valor) => {
    if (valor === '1a1') setSearchParams({ tab: '1a1' }, { replace: true })
    else if (valor === 'time') setSearchParams({ tab: 'time' }, { replace: true })
    else setSearchParams({}, { replace: true })
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title={t('Gestão')}
        description={t('Reviews por pessoa, conversas 1:1 e acompanhamento semanal do time.')}
      />
      <Tabs
        tabs={[
          { value: 'reviews', label: t('Reviews') },
          { value: '1a1', label: t('1:1') },
          { value: 'time', label: t('Time') },
        ]}
        value={tab}
        onValueChange={changeTab}
        ariaLabel={t('Telas de gestão')}
      />
      {tab === '1a1' ? <UmAUm embedded /> : tab === 'time' ? <Time embedded /> : <Reviews embedded />}
    </div>
  )
}
