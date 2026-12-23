import { useSearchParams } from 'react-router-dom'
import { t } from '../i18n'
import { PageHeader, Tabs } from '../ui'
import Reviews from './Reviews.jsx'
import PrReviews from './PrReviews.jsx'
import CodeReview from './CodeReview.jsx'

// Reviews num só lugar: avaliações semanais por pessoa, reviews de PR e code review de branches.
export default function ReviewsHub() {
  const [searchParams, setSearchParams] = useSearchParams()
  const rawTab = searchParams.get('tab')
  const tab = rawTab === 'pr' ? 'pr' : rawTab === 'code' ? 'code' : 'semanais'

  const changeTab = (valor) => {
    if (valor === 'code') setSearchParams({ tab: 'code' }, { replace: true })
    else if (valor === 'pr') setSearchParams({ tab: 'pr' }, { replace: true })
    else setSearchParams({}, { replace: true })
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title={t('Reviews')}
        description={t('Avaliações semanais por pessoa, reviews de pull requests e code review de branches.')}
      />
      <Tabs
        tabs={[
          { value: 'semanais', label: t('Semanais') },
          { value: 'pr', label: t('Reviews de PR') },
          { value: 'code', label: t('Code Review') },
        ]}
        value={tab}
        onValueChange={changeTab}
        ariaLabel={t('Tipos de review')}
      />
      {tab === 'code' ? <CodeReview embedded /> : tab === 'pr' ? <PrReviews embedded /> : <Reviews embedded />}
    </div>
  )
}
