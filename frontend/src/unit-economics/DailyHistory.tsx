import type { DailyHistoryState } from './useDailyHistory'
import { Icon } from '../layout/Icon'
import { dateLabel } from '../dates'
import { format as numberText } from './format'
import { HistoryChart, HistoryControls, HistoryTable } from './History'
import { useHistorySize } from './HistorySize'
import { chartGeometry, valueScale, type DailyPoint } from './dailyChart'

function format(value: number | null, unit = '') {
  return numberText(value, unit ? ' ' + unit : '', unit === '₽' ? 'money' : 'auto')
}

export function HistorySettings({ history }: { history: DailyHistoryState }) {
  const { hasData, options, toggleSettings } = history
  if (!hasData) return null
  return <button type="button" className="history-settings" aria-label="Настройки графика"
    title="Настройки графика" aria-controls={options.id} aria-expanded={!options.hidden} onClick={toggleSettings}>
    <Icon name="admin" className="ym-icon" />
  </button>
}

export function DailyTable({ history }: { history: DailyHistoryState }) {
  const { days, series } = history
  return <HistoryTable days={days} date={day => dateLabel(day.day)}
    note={day => day.complete === false && <small title={day.messages?.join('\n')}> · неполные данные</small>}
    columns={series.map(({ key, label, read, unit }) => ({ key, label, render: (day: DailyPoint) => format(read(day), unit) }))} />
}

export function DailyChart({ history }: { history: DailyHistoryState }) {
  const { days, period, series, title: label, options, hasData, fixed, length, setLength, hidden, toggle } = history
  const { width, height, ref, style } = useHistorySize()
  if (!hasData) return <p className="ue1c-empty">Нет данных истории за выбранный период.</p>
  const periods = !fixed && [7, 14, 30].map(count =>
    <button type="button" key={count} aria-pressed={count === length} onClick={() => setLength(count)}>{count} дней</button>)
  const levels = [100, 75, 50, 25, 0]
  const { left, right, span, step, x, y, ticks } = chartGeometry(period, width, height, series[0].bars)
  const lines = series.filter(line => !hidden.has(line.key)).map(line => {
    const {key, label, read, unit} = line
    const values = days.map(read)
    return {
      key, label, values, bars: line.key === 'orders' && line.bars, format: (value: number) => format(value, unit),
      y: valueScale(values, y),
    }
  })

  return <div className="ue1c-chart-card ue1c-ym-chart">
    <HistoryControls options={options} periods={periods}>
      {series.map(({ key, label, read }) => {
        const available = days.some(day => read(day) !== null)
        return <label className={`is-${key}`} key={key}>
          <input type="checkbox" checked={available && !hidden.has(key)} disabled={!available}
            onChange={() => toggle(key)} />{label}
        </label>
      })}
      <small>Шкала каждого показателя от минимума до максимума с учётом нуля.</small>
    </HistoryControls>
    <HistoryChart
      svg={{ ref, className: 'ue1c-chart', style, 'aria-label': label }}
      dates={days.map(day => day.day)} x={i => x(days[i].day)} focusPoints
      hitArea={{ width: Math.max(1, span ? step : right - left), top: 12, bottom: height - 32 }}
      details={i => <>
        <strong>{dateLabel(days[i].day)}</strong>
        {series.filter(line => !hidden.has(line.key)).map(({ key, label, read, unit }) =>
          <span key={key} className={`is-${key}`}>{label}<b>{format(read(days[i]), unit)}</b></span>)}
        {days[i].complete === false && <small>неполные данные {days[i].messages?.join(', ')}</small>}
      </>}
      lines={lines}
      axes={<>
        {levels.map(level => <g key={level}>
          <line x1={left - 6} y1={y(level)} x2={right + 6} y2={y(level)} className="ue1c-chart-grid" />
          <text x={left - 12} textAnchor="end" y={y(level) + 4} className="ue1c-chart-y">{level}%</text>
        </g>)}
        {ticks.map(day => <text key={day} x={x(day)} y={height - 8}
          textAnchor="middle" className="ue1c-chart-x">{dateLabel(day)}</text>)}
      </>}
    />
  </div>
}
