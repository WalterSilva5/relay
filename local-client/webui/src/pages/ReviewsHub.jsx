import { useSearchParams } from 'react-router-dom'
import { t } from '../i18n'
import { PageHeader, Tabs } from '../ui'
import Reviews from './Reviews.jsx'
import PrReviews from './PrReviews.jsx'

// Reviews num só lugar: avaliações semanais por pessoa e reviews de PR.
export default function ReviewsHub() {
  const [searchParams, setSearchParams] = useSearchParams()
  const tab = searchParams.get('tab') === 'pr' ? 'pr' : 'semanais'

  return (
    <div className="space-y-6">
      <PageHeader
        title={t('Reviews')}
        description={t('Avaliações semanais por pessoa e reviews de pull requests.')}
      />
      <Tabs
        tabs={[
          { value: 'semanais', label: t('Semanais') },
          { value: 'pr', label: t('Reviews de PR') },
        ]}
        value={tab}
        onValueChange={(valor) => setSearchParams(valor === 'pr' ? { tab: 'pr' } : {}, { replace: true })}
        ariaLabel={t('Tipos de review')}
      />
      {tab === 'pr' ? <PrReviews embedded /> : <Reviews embedded />}
    </div>
  )
}
