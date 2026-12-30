import { useId, useState } from 'react'
import { dateLabel } from '../dates'
import { metrics, type DailyPoint, type Period, type Series } from './dailyChart'

export function useDailyHistory(points: DailyPoint[], {units, period: selectedPeriod, orderBars = false}: {
  units: string; period?: Period; orderBars?: boolean
}) {
  const [length, setLength] = useState(7)
  const [open, setOpen] = useState(false)
  const [hidden, setHidden] = useState<Set<Series>>(() => new Set())
  const id = useId()
  const days = selectedPeriod ? points : points.slice(-length)
  const period = selectedPeriod ?? {period_from: days[0]?.day, period_to: days.at(-1)?.day ?? ''}
  const title = days.length || selectedPeriod
    ? `Динамика: ${dateLabel(period.period_from)} — ${dateLabel(period.period_to)}` : 'Динамика'
  const series = metrics(units, orderBars)
  const hasData = days.some(day => series.some(line => line.read(day) !== null))

  function toggle(key: Series) {
    setHidden(previous => {
      const next = new Set(previous)
      if (next.has(key)) next.delete(key)
      else next.add(key)
      return next
    })
  }

  return { hidden, toggle, title, days, period, series, hasData, length, setLength, fixed: !!selectedPeriod,
    options: { id, hidden: !open }, toggleSettings: () => setOpen(previous => !previous) }
}

export type DailyHistoryState = ReturnType<typeof useDailyHistory>
