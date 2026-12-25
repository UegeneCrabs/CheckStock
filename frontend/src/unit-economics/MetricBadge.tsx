import type { ReactNode } from 'react'

type Props = { children: ReactNode; className?: string; title?: string }

export function MetricBadge({children, className = '', title}: Props) {
  return <span className={('metric-badge ' + className).trim()} data-measure-part="badge" title={title}>{children}</span>
}
