import { useState } from 'react'
import type { Detail, HistoryDay, Period } from './api'
import { format, numeric } from './products'

const series = [
  { key: 'orders', label: 'Заказы', read: (item: HistoryDay) => item.net_orders_count ?? item.orders_count, unit: '' },
  { key: 'buyouts', label: 'Выкупы, расчёт', read: (item: HistoryDay) => item.expected_buyouts, unit: '' },
  { key: 'ads', label: 'Реклама', read: (item: HistoryDay) => item.advertising_spend, unit: '₽' },
  { key: 'margin', label: 'Прибыль', read: (item: HistoryDay) => item.profit, unit: '₽' },
] as const
type Series = typeof series[number]['key']

function dayNumber(day: string) {
  return Date.parse(day + 'T00:00:00Z') / 86_400_000
}

function dayLabel(day: string) {
  return day.split('-').reverse().join('.')
}

export function ProductHistory({ history, period }: { history?: Detail['history']; period: Period }) {
  const days = [...(history ?? [])].sort((left, right) => left.day.localeCompare(right.day))
  const [hidden, setHidden] = useState<Set<Series>>(() => new Set())
  const start = dayNumber(period.period_from)
  const end = dayNumber(period.period_to)
  const knownValues = days.flatMap(day => series.flatMap(line => numeric(line.read(day)) ?? []))
  const top = Math.max(1, ...knownValues)
  const bottom = Math.min(0, ...knownValues)
  const x = (day: string) => start === end ? 220 : 52 + 348 * (dayNumber(day) - start) / Math.max(1, end - start)
  const y = (amount: number) => 16 + 158 * (top - amount) / (top - bottom)
  const label = `Динамика: ${dayLabel(period.period_from)} — ${dayLabel(period.period_to)}`

  function toggle(key: Series) {
    setHidden(previous => {
      const next = new Set(previous)
      if (next.has(key)) next.delete(key)
      else next.add(key)
      return next
    })
  }

  return <section className="ue1c-calculator ue1c-drawer-section ue1c-ym-chart">
    <header className="ue1c-calculator-head"><h3>{label}</h3></header>
    {!knownValues.length ? <p className="ue1c-empty">Нет данных истории за выбранный период.</p> :
      <div className="ue1c-chart-card">
        <div className="ue1c-chart-controls">
          {series.map(({ key, label, read }) => {
            const available = days.some(day => numeric(read(day)) !== null)
            return <label className={`is-${key}`} key={key}>
              <input type="checkbox" checked={available && !hidden.has(key)} disabled={!available}
                onChange={() => toggle(key)} />{label}
            </label>
          })}
        </div>
        <svg className="ue1c-chart" viewBox="0 0 440 220" role="group" aria-label={label}>
          {[top, (top + bottom) / 2, bottom].map(level => <g key={level}>
            <line x1="45" y1={y(level)} x2="407" y2={y(level)} className="ue1c-chart-grid" />
            <text x="2" y={y(level) + 3} className="ue1c-chart-y">{format(level)}</text>
          </g>)}
          {series.filter(line => !hidden.has(line.key)).map(({ key, label, read, unit }) => {
            const points = days.map(day => ({ day: day.day, value: numeric(read(day)) }))
            const paths = points.flatMap((point, index) => {
              if (point.value === null) return []
              const previous = points[index - 1]
              const extendsLine = previous && previous.value !== null && dayNumber(previous.day) + 1 === dayNumber(point.day)
              return [(extendsLine ? 'L' : 'M') + x(point.day) + ',' + y(point.value)]
            })
            return <g key={key} aria-label={label}>
              <path className={`ue1c-chart-line is-${key}`} d={paths.join(' ')} />
              {points.flatMap(({ day, value }) => {
                if (value === null) return []
                const title = `${dayLabel(day)} · ${label}: ${format(value, unit)}`
                return [<circle key={day} cx={x(day)} cy={y(value)} r="3"
                  className={`ue1c-chart-point is-${key}`} tabIndex={0} aria-label={title}><title>{title}</title></circle>]
              })}
            </g>
          })}
          {[...new Set([period.period_from, period.period_to])].map(day => <text key={day} x={x(day)} y="204"
            textAnchor="middle" className="ue1c-chart-x">{dayLabel(day)}</text>)}
        </svg>
      </div>}
    {days.length > 0 && <details className="ym-history">
      <summary>История по дням</summary>
      <table>
        <thead><tr><th scope="col">Дата</th>{series.map(({ key, label }) => <th key={key} scope="col">{label}</th>)}</tr></thead>
        <tbody>{[...days].reverse().map(day => <tr key={day.day}>
          <th scope="row">{day.day}{day.complete === false && <small title={day.messages?.join('\n')}> · неполные данные</small>}</th>
          {series.map(({ key, read, unit }) => <td key={key}>{format(read(day), unit)}</td>)}
        </tr>)}</tbody>
      </table>
    </details>}
  </section>
}
