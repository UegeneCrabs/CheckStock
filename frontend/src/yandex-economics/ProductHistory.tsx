import { useState } from 'react'

const days = [
  { date: '2026-10-01', orders: 8, buyouts: 6, ads: 250, profit: 480, bar: [90.3, 68.7, 105.3] },
  { date: '2026-10-02', orders: 12, buyouts: 10, ads: 340, profit: 760, bar: [209, 16, 158] },
  { date: '2026-10-03', orders: 9, buyouts: 7, ads: 280, profit: 410, bar: [327.7, 55.5, 118.5] },
]

// Geometry of the legacy chart with the same three synthetic days.
const grid = [
  { y: 16, label: '915' }, { y: 68.7, label: '610' }, { y: 121.3, label: '305' }, { y: 174, label: '0' },
]

const drrAxis = [{ y: 19, label: '25%' }, { y: 98, label: '12,5%' }, { y: 177, label: '0%' }]

const series = [
  { key: 'orders', label: 'Заказы ×10' },
  { key: 'stock', label: 'Остатки', points: '101.3,16.0 220.0,36.8 338.7,57.6' },
  { key: 'margin', label: 'Прибыль', points: '101.3,91.1 220.0,42.8 338.7,103.2' },
  { key: 'ads', label: 'Реклама', points: '101.3,130.8 220.0,115.3 338.7,125.7' },
  { key: 'drr', label: 'Общий ДРР', points: '101.3,110.8 220.0,91.8 338.7,104.5' },
  { key: 'price', label: 'Цена с СПП, ₽', points: '101.3,18.6 220.0,16.0 338.7,18.6' },
  { key: 'deliveries', label: 'Доставлено ×10', points: '101.3,95.0 220.0,42.3 338.7,81.8' },
  { key: 'salesBoost', label: 'Буст продаж', unavailable: true },
  { key: 'impressionsBoost', label: 'Буст показов', unavailable: true },
  { key: 'compare', label: 'Заказы неделей ранее', unavailable: true },
]

export function ProductHistory() {
  const [visible, setVisible] = useState(() => new Set(series.filter(line => !line.unavailable).map(line => line.key)))

  function toggle(key: string, checked: boolean) {
    setVisible(previous => {
      const next = new Set(previous)
      if (checked) next.add(key)
      else next.delete(key)
      return next
    })
  }

  return <section className="ue1c-calculator ue1c-drawer-section ue1c-ym-chart">
    <header className="ue1c-calculator-head"><h3>Динамика за 14 дней</h3></header>
    <div className="ue1c-chart-card">
      <div className="ue1c-chart-controls">
        {series.map(({ key, label, unavailable }) => <label className={`is-${key}`} key={key}>
          <input type="checkbox" checked={visible.has(key)} disabled={unavailable}
            onChange={event => toggle(key, event.target.checked)} />{label}
        </label>)}
      </div>
      <div className="ue1c-chart-daily-sales" aria-label="Заказы по дням в штуках">
        <span className="ue1c-chart-daily-sales-label">Заказы<small>шт.</small></span>
        {days.map(day => <span className="ue1c-chart-daily-sales-value" key={day.date}>{day.orders}</span>)}
      </div>
      <svg className="ue1c-chart" viewBox="0 0 440 220" role="img" aria-label="Динамика за 14 дней, данные с 1 по 3 октября">
        <text x="7" y="9" className="ue1c-chart-y">₽</text>
        {grid.map(({ y, label }) => <g key={y}>
          <line x1="42" y1={y} x2="398" y2={y} className={label === '0' ? 'ue1c-chart-zero' : 'ue1c-chart-grid'} />
          <text x="2" y={y + 3} className={`ue1c-chart-y${label === '0' ? ' ue1c-chart-zero-label' : ''}`}>{label}</text>
        </g>)}
        {visible.has('drr') && drrAxis.map(({ y, label }) =>
          <text key={label} x="438" y={y} textAnchor="end" className="ue1c-chart-y ue1c-chart-y--drr">{label}</text>)}
        {visible.has('orders') && days.map(({ date, bar: [x, y, height] }) =>
          <rect key={date} x={x} y={y} width="22" height={height} rx="2" className="ue1c-chart-bar" />)}
        {series.filter(({ key, points }) => points && visible.has(key)).map(({ key, points }) =>
          <polyline key={key} className={`ue1c-chart-line is-${key}`} points={points} />)}
        {days.map(({ date, bar: [x] }) => <text key={date} x={x + 11} y="204" textAnchor="middle" className="ue1c-chart-x">
          {date.slice(5).split('-').reverse().join('.')}
        </text>)}
      </svg>
    </div>
    <details className="ym-history">
      <summary>История по дням</summary>
      <table>
        <thead><tr>{['Дата', 'Заказы', 'Выкупы, расчёт', 'Реклама', 'Прибыль'].map(label =>
          <th key={label} scope="col">{label}</th>)}</tr></thead>
        <tbody>{[...days].reverse().map(day => <tr key={day.date}>
          <td>{day.date}</td><td>{day.orders}</td><td>{day.buyouts}</td><td>{day.ads} ₽</td><td>{day.profit} ₽</td>
        </tr>)}</tbody>
      </table>
    </details>
  </section>
}
