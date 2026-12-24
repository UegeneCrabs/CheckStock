import { EconomicsLayout } from '../unit-economics/EconomicsLayout'
import type { Context } from './api'
import { Dashboard } from './Dashboard'
import { useResource } from './store'
import { Failure, Shimmer } from './ui'
import './ozon.css'

const styles = [
  'shared/logistics.css?v=20261020-volume',
  'ozon/prices.css?v=20261210-narrow-card',
  'ozon/calculator-help.css?v=20261029-click',
  'ozon/history-chart.css?v=20261212-ozon-zero',
  'ozon/promotions.css?v=20261210-narrow-card',
  'ozon/dashboard-layout.css?v=20261224-economics-layout',
]

export default function OzonEconomics({userId}: {userId: number}) {
  const context = useResource<Context>('context', '/api/ui/context')
  return <EconomicsLayout marketplace="Ozon" className="ozon-economics" styles={styles}>
    {context.loading && !context.data && <Shimmer rows={8} label="Загружаем юнит-экономику Ozon" />}
    {context.error && <Failure error={context.error} retry={context.retry} />}
    {context.data && (context.data.economics_preview
      ? <Dashboard key={userId} context={context.data} userId={userId} />
      : <section className="panel"><h1>Раздел Ozon в разработке</h1></section>)}
  </EconomicsLayout>
}
