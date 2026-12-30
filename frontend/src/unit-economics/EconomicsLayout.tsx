import { useEffect, type CSSProperties, type ReactNode } from 'react'
import './layout.css'
import '../yandex-economics/yandex-economics.css'

const sharedStyles = [
  'shared/dashboard.css?v=20261224-economics-layout',
  'shared/categories.css?v=20261020',
]
export const ozonDashboardStyle = 'ozon/dashboard-layout.css?v=20261224-economics-layout'

type LayoutProps = {
  marketplace: string
  className: string
  styles: readonly string[]
  children: ReactNode
}

export function EconomicsLayout({ marketplace, className, styles, children }: LayoutProps) {
  useEffect(() => {
    document.title = 'CheckStock — Юнит-экономика 1С — ' + marketplace
  }, [marketplace])

  return <div className={'content--unit-1c ' + className}>
    <link rel="stylesheet" href="/static/common/table-filter.css" />
    {[...sharedStyles, ...styles].map(file =>
      <link rel="stylesheet" key={file} href={'/static/economics/' + file} />)}
    {children}
  </div>
}

type PageProps = {
  label: string
  className: string
  hasDetail: boolean
  calculatorScale?: number
  children: ReactNode
}

export function EconomicsPage({ label, className, hasDetail, calculatorScale, children }: PageProps) {
  return <section aria-label={label}
    style={calculatorScale == null ? undefined : { '--calculator-scale': calculatorScale / 100 } as CSSProperties}
    className={`ue1c-page ${className} has-totals${hasDetail ? ' has-detail' : ''}`}>
    {children}
  </section>
}
