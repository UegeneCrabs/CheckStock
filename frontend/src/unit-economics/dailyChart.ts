export type DailyPoint = {
  day: string
  orders: number | null
  units: number | null
  ads: number | null
  margin: number | null
  complete?: boolean
  messages?: string[]
}
export type Period = {period_from: string; period_to: string}

export function metrics(units: string, orderBars: boolean) {
  return [
    { key: 'orders', bars: orderBars, label: 'Заказы', read: (item: DailyPoint) => item.orders, unit: '' },
    { key: 'buyouts', label: units, read: (item: DailyPoint) => item.units, unit: '' },
    { key: 'ads', label: 'Реклама', read: (item: DailyPoint) => item.ads, unit: '₽' },
    { key: 'margin', label: 'Прибыль', read: (item: DailyPoint) => item.margin, unit: '₽' },
  ] as const
}
export type Series = ReturnType<typeof metrics>[number]['key']

function dayNumber(day: string) {
  return Date.parse(day + 'T00:00:00Z') / 86_400_000
}

export function chartGeometry(period: Period, width: number, height: number, bars: boolean) {
  const start = dayNumber(period.period_from)
  const end = dayNumber(period.period_to)
  const left = 46
  const right = Math.max(left, width - 36)
  const span = end - start
  const inset = bars ? Math.min(24, (right - left) / (2 * (span + 1))) : 0
  const step = (right - left - 2 * inset) / Math.max(1, span)
  const x = (day: string) => span === 0 ? (left + right) / 2 : left + inset + step * (dayNumber(day) - start)
  const y = (percent: number) => 12 + (height - 44) * (1 - percent / 100)
  const intervals = Math.min(span, Math.max(1, Math.floor((right - left - 2 * inset) / 76)))
  const ticks = Array.from({length: intervals + 1}, (_, i) =>
    new Date((start + Math.round(i * span / (intervals || 1))) * 86_400_000).toISOString().slice(0, 10))
  return { left, right, span, step, x, y, ticks }
}

export function valueScale(values: (number | null)[], y: (percent: number) => number) {
  const valid = values.filter(value => value !== null)
  const low = Math.min(0, ...valid)
  const range = Math.max(0, ...valid) - low
  return (value: number) => y(range ? 100 * (value - low) / range : 0)
}
