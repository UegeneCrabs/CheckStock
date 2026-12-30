import { useState } from 'react'
import { EconomicsBlockList } from '../unit-economics/EconomicsBlocks'
import { useEconomicsBlocks } from '../unit-economics/useEconomicsBlocks'
import { CalculatorTools } from '../unit-economics/CalculatorLayout'
import type { AddressedCalculation, Period } from './api'
import { Calculator } from './Calculator'
import { DailyChart, DailyTable, HistorySettings } from '../unit-economics/DailyHistory'
import { useProductHistory } from './ProductHistory'

const ids = ['calculator', 'chart', 'history'] as const
const initialOpen = { calculator: true, chart: true, history: false }

export function EconomicsBlocks({ calculation, period, preview }: {
  calculation: AddressedCalculation; period: Period; preview: boolean
}) {
  const blocks = useEconomicsBlocks(ids, initialOpen, 'checkstock.yandex.unitEconomics.blockOrder.v1')
  const [detailed, setDetailed] = useState(false)
  const scheme = calculation.ym_economics?.scheme ?? 'FBY'
  const [model, setModel] = useState<string>(scheme)
  const days = [...(calculation.ym_economics?.history ?? [])].sort((a, b) => a.day.localeCompare(b.day))
  const history = useProductHistory(days, preview ? undefined : period)

  return <EconomicsBlockList {...blocks} prefix="ym-" content={{
    calculator: {
      title: 'Расчёт чистой прибыли',
      className: 'ym-economics ue-calculator',
      tools: <div className="ym-calculator-tools">
        <CalculatorTools controls="yandex-details" checked={detailed} onChange={setDetailed} scheme={preview ? model : scheme}
          schemes={preview ? ['FBY', 'FBS'] : undefined} onScheme={setModel}
          help={{title: 'Справка', disabled: !preview}} reset={{disabled: !preview}} />
      </div>,
      body: <Calculator calculation={calculation} preview={preview} detailed={detailed} />,
    },
    chart: { title: history.title, tools: <HistorySettings history={history} />, body: <DailyChart history={history} /> },
    history: days.length ? { title: 'История по дням', body: <DailyTable history={history} /> } : undefined,
  }} />
}
