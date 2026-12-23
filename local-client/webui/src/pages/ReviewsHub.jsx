import { Navigate, useSearchParams } from 'react-router-dom'
import { t } from '../i18n'
import { PageHeader, Tabs } from '../ui'
import PrReviews from './PrReviews.jsx'
import CodeReview from './CodeReview.jsx'

// Reviews de código num só lugar: reviews de pull requests e code review de branches.
export default function ReviewsHub() {
  const [searchParams, setSearchParams] = useSearchParams()
  const rawTab = searchParams.get('tab')

  // Reviews por pessoa agora ficam na tela de Gestão, junto com o 1:1.
  if (rawTab === 'semanais') {
    return <Navigate to="/gestao?tab=reviews" replace />
  }

  const tab = rawTab === 'code' ? 'code' : 'pr'

  const changeTab = (valor) => {
    if (valor === 'code') setSearchParams({ tab: 'code' }, { replace: true })
    else if (valor === 'pr') setSearchParams({ tab: 'pr' }, { replace: true })
    else setSearchParams({}, { replace: true })
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title={t('Reviews de código')}
        description={t('Reviews de pull requests e code review de branches.')}
      />
      <Tabs
        tabs={[
          { value: 'pr', label: t('Reviews de PR') },
          { value: 'code', label: t('Code Review') },
        ]}
        value={tab}
        onValueChange={changeTab}
        ariaLabel={t('Tipos de review')}
      />
      {tab === 'code' ? <CodeReview embedded /> : <PrReviews embedded />}
    </div>
  )
}
