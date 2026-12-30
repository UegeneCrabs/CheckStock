import type { ComponentProps, ReactNode } from 'react'
import { useChartTooltip } from './useChartTooltip'
import { createPortal } from 'react-dom'
import { dateLabel } from '../dates'
import './History.css'

export function HistoryControls({ children, periods, options }: {
  children: ReactNode; periods?: ReactNode; options: {id: string; hidden: boolean}
}) {
  return <div {...options} className="history-options" role="group" aria-label="Настройки графика">
    <div className="ue1c-chart-controls history-metrics" role="group" aria-label="Показатели графика">
      {children}
    </div>
    {periods && <div className="history-actions" role="group" aria-label="Период графика">{periods}</div>}
  </div>
}

interface ChartSeries {
  bars?: boolean
  key: string
  label: string
  values: (number | null)[]
  y: (value: number) => number
  format: (value: number) => string
}

interface HistoryChartProps {
  svg: ComponentProps<'svg'>
  dates: string[]
  lines: ChartSeries[]
  x: (index: number) => number
  axes: ReactNode
  hitArea: { width: number; top: number; bottom: number }
  details: (index: number) => ReactNode
  focusPoints?: boolean
}

export function HistoryChart({ svg, dates, lines, x, axes, hitArea, details, focusPoints }: HistoryChartProps) {
  const { day, tipId, guide, tip, select, leave, keepOpen } = useChartTooltip(dates.length)
  const active = day !== null

  return <>
    <svg {...svg} role="group" aria-describedby={active ? tipId : undefined}
      onPointerLeave={event => { if (event.pointerType !== 'touch') leave() }}
      onPointerCancel={() => select(null)} onBlur={() => select(null)}
      onKeyDown={event => {
        if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return
        event.preventDefault()
        const next = (day ?? dates.length - 1) + (event.key === 'ArrowLeft' ? -1 : 1)
        select(Math.max(0, Math.min(dates.length - 1, next)))
      }}>
      {axes}
      {lines.map(({ key, label, values, y, format, bars }) => {
        if (bars) {
          const width = Math.min(42, hitArea.width * .76)
          return <g key={key} aria-label={label}>
            {values.map((value, i) => value !== null && <rect key={dates[i]} className="history-order-bar"
              x={x(i) - width / 2} width={width} y={y(value)} height={Math.max(0, hitArea.bottom - y(value))} rx={2}
              aria-label={`${dateLabel(dates[i])} · ${label}: ${format(value)}`}
              tabIndex={focusPoints ? 0 : undefined} onFocus={() => select(i)} />)}
          </g>
        }
        const paths = values.flatMap((value, i) => {
          if (value === null) return []
          const connected = values[i - 1] != null && Date.parse(dates[i]) - Date.parse(dates[i - 1]) === 86_400_000
          return [(connected ? 'L' : 'M') + x(i) + ',' + y(value)]
        })
        return <g key={key} aria-label={label}>
          <path className={`ue1c-chart-line is-${key}`} d={paths.join(' ')} />
          {values.map((value, i) => {
            if (value === null) return null
            const title = `${dateLabel(dates[i])} · ${label}: ${format(value)}`
            return <circle key={dates[i]} cx={x(i)} cy={y(value)} r={focusPoints ? 3 : 2}
              className={`ue1c-chart-point is-${key}`} tabIndex={focusPoints ? 0 : undefined}
              aria-label={title} onFocus={() => select(i)} />
          })}
        </g>
      })}
      {dates.map((date, i) => <rect key={date} className="ue1c-chart-hit"
        x={x(i) - hitArea.width / 2} y={hitArea.top} width={hitArea.width} height={hitArea.bottom - hitArea.top}
        tabIndex={focusPoints ? undefined : 0} aria-label={focusPoints ? undefined : date}
        onPointerEnter={() => select(i)} onPointerDown={() => select(i)} onFocus={() => select(i)} />)}
      {active && <line ref={guide} className="history-guide" x1={x(day)} x2={x(day)} y1={hitArea.top} y2={hitArea.bottom} />}
    </svg>
    {active && createPortal(<div key={day} ref={tip} id={tipId} className="history-tip" role="tooltip"
      onPointerEnter={keepOpen} onPointerLeave={leave}>
      {details(day)}
    </div>, document.body)}
  </>
}

interface HistoryTableProps<Day> {
  days: Day[]
  date: (day: Day) => string
  note?: (day: Day) => ReactNode
  columns: { key: string; label: string; render: (day: Day) => ReactNode }[]
}

export function HistoryTable<Day>({ days, date, note, columns }: HistoryTableProps<Day>) {
  return <div className="ym-history">
    <table>
      <thead><tr><th scope="col">Дата</th>{columns.map(({ key, label }) => <th key={key} scope="col">{label}</th>)}</tr></thead>
      <tbody>{[...days].reverse().map(day => <tr key={date(day)}>
        <th scope="row">{date(day)}{note?.(day)}</th>
        {columns.map(({ key, render }) => <td key={key}>{render(day)}</td>)}
      </tr>)}</tbody>
    </table>
  </div>
}
