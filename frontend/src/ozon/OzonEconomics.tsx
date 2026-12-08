import { useEffect } from 'react'
import type { Context } from './api'
import { Dashboard } from './Dashboard'
import { useResource } from './store'
import { Failure, Shimmer } from './ui'
import './ozon.css'

const styles = [
  'shared/dashboard.css?v=20261204-ozon-product-filter',
  'shared/categories.css?v=20261020',
  'shared/logistics.css?v=20261020-volume',
  'ozon/prices.css?v=20261116-ozon-columns',
  'ozon/calculator-help.css?v=20261029-click',
  'ozon/promotions.css?v=20261029-entry',
]

export default function OzonEconomics({userId}: {userId: number}) {
  const context = useResource<Context>('context', '/api/ui/context')
  useEffect(() => {
    document.title = 'CheckStock — Юнит-экономика 1С — Ozon'
  }, [])
  return <div className="content--unit-1c ozon-economics">
    <link rel="stylesheet" href="/static/common/table-filter.css" />
    {styles.map((file) => <link rel="stylesheet" key={file} href={'/static/economics/' + file} />)}
    {context.loading && !context.data && <Shimmer rows={8} label="Загружаем юнит-экономику Ozon" />}
    {context.error && <Failure error={context.error} retry={context.retry} />}
    {context.data && (context.data.economics_preview
      ? <Dashboard context={context.data} userId={userId} />
      : <section className="panel"><h1>Раздел Ozon в разработке</h1></section>)}
  </div>
}
