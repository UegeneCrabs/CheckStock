import { Fragment, useEffect, useEffectEvent, useLayoutEffect, useRef, useState } from 'react'
import { ozon, productUrl, write } from './api'
import type { Amount, Detail, PriceField } from './api'
import { useResource } from './store'
import { Failure, Modal, Shimmer } from './ui'
import { format, formatTime, marginLabels, reason } from './format'
import { Operations } from './Operations'

import { logisticsFields, originalCalculation, priceLabels } from './calculation'
import type { Calculation, LogisticsEstimate, LogisticsOverrides, PriceRequest, Prices, Scenario } from './calculation'

const priceFields = Object.keys(priceLabels) as PriceField[]
const advertisingFields: Record<string, string> = {
  orders_count: 'Заказы без ранних отмен · 7 дней', turnover: 'ТО без ранних отмен · 7 дней',
  total_drr: 'Общий ДРР %',
}
const drrFormula = 'ДРР = расходы за период / (ТО без ранних отмен за тот же период × выкуп / 100) × 100%.'
const adCostTitles = {click: 'Расходы за клики', order: 'Расходы за заказы'}
const adCostFields = [
  {key: 'drr', label: 'ДРР', unit: '%'},
  {key: 'per_unit', label: 'На штуку', unit: '₽'},
  {key: 'spend', label: 'Всего', unit: '₽'},
] as const
const dayLabel = (day: string) => day.split('-').reverse().join('.')
const scenarioFields: Record<string, string> = {
  purchase: marginLabels.purchase, fulfillment: marginLabels.fulfillment, logistics_amount: marginLabels.logistics_amount,
  buyout_percent: 'Выкуп, %', ...advertisingFields, advertising_amount: marginLabels.advertising_amount,
}
const secondaryCosts = {
  unallocated_percent: 'Прочие расходы, %', unallocated_amount: marginLabels.unallocated_amount,
  acquiring_percent: 'Эквайринг, %', acquiring_amount: marginLabels.acquiring_amount,
  vat_percent: 'НДС, %', vat_amount: marginLabels.vat_amount, usn_percent: 'УСН, %', usn_amount: marginLabels.usn_amount,
}
const compact = ['purchase', 'fulfillment', 'total_drr', 'buyout_percent']
const decimalInputFormat = new Intl.NumberFormat('en-US', {useGrouping: false, maximumFractionDigits: 2})
type Edit = {field: string; value: Amount | null}
interface Tariff {id: string; group: string; category: string; type_name: string}
interface Quote {store_slug: string; article: string; target_price: Amount | null}

function numericInput(value: unknown) {
  return typeof value === 'number' || typeof value === 'string' ? String(value) : ''
}

function storageHint(product: Detail, manual: boolean) {
  if (manual) return 'Сумма на штуку задана вручную в этой карточке.'
  if (product.storage.fbs_only_zero) return 'За последние 30 дней были только заказы FBS. В отчёте нет начислений за хранение. Затраты на ФФ учитываются отдельно.'
  const estimate = product.new_product_costs?.storage
  if (estimate) return 'Средняя по магазину за ' + dayLabel(estimate.period.start) + ' — ' + dayLabel(estimate.period.end)
    + '. Расходы на хранение всего магазина / сумму ожидаемых выкупов FBO за период отчёта.'
  const snapshot = product.storage.snapshot
  if (!snapshot) return 'Нет снимка за последние 30 завершённых дней.'
  const dates = dayLabel(snapshot.period.start) + ' — ' + dayLabel(snapshot.period.end)
  const basis = snapshot.cost_basis
  if (!basis || basis.buyout_percent == null) return dates + ' · Недостаточно данных для расчёта.'
  return dates + ' · ' + format(snapshot.expenses, ' ₽') + ' / ((' + format(basis.ordered) + ' − ' +
    format(basis.cancelled) + ') × ' + format(basis.buyout_percent, '%') + ')'
}

function logisticsHint(snapshot: Detail['logistics']['snapshot']) {
  const groups = snapshot?.cohorts
  if (!snapshot || !groups) return 'Нет детализации по отправлениям.'
  const period = dayLabel(snapshot.period.start) + ' — ' + dayLabel(snapshot.period.end) + '. '
  if (!groups.quantities_known) return period + 'Количество единиц с начислениями не подтверждено.'
  if (!groups.retained_units) return period + 'В завершённой выборке нет оставленных покупателями единиц.'
  if (Number(groups.early_expenses) !== 0 && groups.early_units > 0 && groups.early_units === groups.early_cancelled_units) {
    return period + 'Все единицы с упаковкой и забором отменены. (' + format(groups.completed_expenses, ' ₽') +
      ' + ' + format(groups.early_expenses, ' ₽') + ') / ' + groups.retained_units + ' выкупленных шт.'
  }
  if (Number(groups.early_expenses) !== 0 && (!groups.early_units || !snapshot.cost_basis?.buyout_percent)) {
    return period + 'Для распределения расходов на упаковку и забор недостаточно данных об ожидаемых выкупах.'
  }
  const delivery = 'Доставка и возвраты · ' + format(groups.completed_expenses, ' ₽') + ' / ' + groups.retained_units + ' выкупленных шт.'
  const early = 'Упаковка и забор · ' + format(groups.early_expenses, ' ₽')
  const expected = Number(groups.early_expenses) === 0 ? '' :
    ' / ((' + groups.early_units + ' − ' + groups.early_cancelled_units + ') × ' + format(snapshot.cost_basis?.buyout_percent) + ' / 100)'
  return period + delivery + '. ' + early + expected
}

function setEdit(edits: Edit[], field: string, value: string) {
  return [...edits.filter((edit) => edit.field !== field), {field, value: value === '' ? null : value.replace(',', '.')}]
}

function percentDifference(base: Amount | null, changed: Amount | null) {
  return base != null && changed != null && Number(base) > 0 ? (Number(base) - Number(changed)) / Number(base) * 100 : null
}

export function Calculator({product, calculation, setCalculation, onApplied}: {
  product: Detail; calculation: Calculation | null; setCalculation: (calculation: Calculation | null) => void; onApplied: () => void
}) {
  const original = originalCalculation(product)
  const [expanded, setExpanded] = useState(false)
  const [priceEdits, setPriceEdits] = useState<Edit[]>([])
  const [scenarioEdits, setScenarioEdits] = useState<Edit[]>([])
  const [manualCategory, setManualCategory] = useState<string | null>(null)
  const [categorySearch, setCategorySearch] = useState('')
  const [target, setTarget] = useState({type: 'roi', value: ''})
  const [pendingFor, setPendingFor] = useState<string | null>(null)
  const [error, setError] = useState<Error | null>(null)
  const [priceSave, setPriceSave] = useState(false)
  const [priceHistory, setPriceHistory] = useState(false)
  const [limitsOpen, setLimitsOpen] = useState(false)
  const [minimum, setMinimum] = useState<string | null>(null)
  const limits = useResource<{min_price: Amount | null; price: Amount | null; currency: string | null}>(
    'price-limits', limitsOpen ? productUrl(ozon + '/prices/limits', product) : null)
  const refreshLimits = limits.retry
  useEffect(() => { if (limitsOpen) void refreshLimits() }, [limitsOpen, refreshLimits])
  const [targetField, setTargetField] = useState<PriceField>('base_price')
  const [targetPrice, setTargetPrice] = useState('')
  const [logistics, setLogistics] = useState(false)
  const [help, setHelp] = useState<'general' | keyof typeof adCostTitles | null>(null)
  const requests = useRef({sequence: 0})
  const [accepted, setAccepted] = useState('')
  const [manualLogistics, setManualLogistics] = useState<LogisticsOverrides | null>(null)
  const category = useResource<{tariff_id: string | null}>('category', expanded ? productUrl(ozon + '/category', product) : null)
  const tariffs = useResource<{items: Tariff[]; effective_from: string}>('tariffs', expanded ? ozon + '/tariffs' : null)
  const quote = useResource<{rows: Quote[]}>('target-price', productUrl(ozon + '/reports/target-price', product))
  const suggestedPrice = quote.data?.rows.find((item) => item.store_slug === product.store_slug && item.article === product.article)?.target_price
  const applied = calculation ?? original
  const estimateSource = product.new_product_costs?.logistics
  const logisticsEstimate = JSON.stringify(applied.values.new_product_costs?.logistics) === JSON.stringify(estimateSource)
    ? applied.values.new_logistics_estimate
    : null
  const estimateOpen = expanded && logistics && !!estimateSource
  const tariffId = manualCategory ?? category.data?.tariff_id ?? undefined
  const signature = JSON.stringify([original, priceEdits, scenarioEdits, tariffId, manualLogistics])
  const pending = pendingFor === signature
  useLayoutEffect(() => {
    const active = requests.current
    return () => { active.sequence++ }
  }, [signature])
  const dirty = accepted !== signature && Boolean(calculation || priceEdits.length || scenarioEdits.length || manualCategory || manualLogistics)
  const shownPrices: Prices & Record<string, Amount | null | undefined> = {
    ...applied.prices.values, ...(dirty && Object.fromEntries(priceEdits.map(({field, value}) => [field, value]))),
  }
  const shownValues = {...applied.values, ...(dirty && Object.fromEntries(scenarioEdits.map(({field, value}) => [field, value])))}
  const storageEdit = scenarioEdits.find(edit => edit.field === 'storage_amount')
  const storageManual = dirty && storageEdit ? storageEdit.value != null : applied.values.storage_manual === true
  const storageEstimate = product.new_product_costs?.storage
  const storageFbs = product.storage.fbs_only_zero
  const storageLabel = storageManual ? 'вручную' : storageFbs ? 'только FBS' : storageEstimate ? 'средняя по магазину' : ''
  const loadStorage = expanded && !!storageEstimate && !calculation && original.values.storage_amount == null
  const result = dirty ? null : applied.values.result ?? product.current_economics
  const week = applied.values.advertising_week
  const advertisingPeriod = week
    ? 'Последние 7 завершённых дней по Москве · ' + dayLabel(week.period.start) + ' — ' + dayLabel(week.period.end) + '.'
    : 'Последние 7 завершённых дней по Москве.'
  const advertisingHint = [
    advertisingPeriod,
    week?.missing_dates?.length ? 'Нет полных данных за ' + week.missing_dates.map(dayLabel).join(', ') + '.' : '',
    week?.partial_dates?.length ? 'Неполные или устаревшие данные за ' + week.partial_dates.map(dayLabel).join(', ') + '.' : '',
  ].filter(Boolean).join('\n')

  async function calculate(mode: 'scenario' | 'target' | 'break-even', logisticsOverrides?: LogisticsOverrides) {
    const active = requests.current
    const attempt = ++active.sequence
    setPendingFor(signature)
    setError(null)
    try {
      const prices: PriceRequest = {...original.prices, tariff_id: tariffId, product_tariff_id: category.data?.tariff_id ?? undefined}
      const linked = await write<Prices>(productUrl(ozon + '/prices/calculate', product), {...prices, initialize: true, edits: priceEdits})
      if (attempt !== active.sequence) return
      const edits = [...scenarioEdits]
      if (priceEdits.length || manualCategory !== null) edits.unshift(
        {field: 'seller_price', value: linked.seller_price}, {field: 'buyer_price', value: linked.black_price},
        {field: 'wallet_price', value: linked.green_price}, {field: 'commission_amount', value: linked.commission_amount ?? null},
      )
      const values = {
        ...original.values, new_logistics_overrides: logisticsOverrides ?? manualLogistics,
      }
      if (mode === 'target' || mode === 'break-even') {
        const outcome = await write<{values: Scenario; prices: Prices}>(productUrl(ozon + '/calculator/target', product), {
          values, edits, prices: {...prices, values: linked},
          target: mode === 'break-even' ? 'margin' : target.type,
          value: mode === 'break-even' ? 0 : target.value.replace(',', '.'),
        })
        if (attempt !== active.sequence) return
        setCalculation({values: outcome.values, prices: {...prices, values: outcome.prices}})
        setPriceEdits(setEdit(priceEdits, 'seller_price', numericInput(outcome.prices.seller_price)))
      } else {
        const next = await write<Scenario>(productUrl(ozon + '/calculator/calculate', product), {values, edits})
        if (attempt !== active.sequence) return
        if (logisticsOverrides) setManualLogistics(logisticsOverrides)
        setCalculation({values: next, prices: {...prices, values: linked}})
      }
      setAccepted(signature)
      return true
    } catch (error) {if (attempt === active.sequence) setError(error as Error)}
    finally {if (attempt === active.sequence) setPendingFor(null)}
  }

  const recalculate = useEffectEvent(() => void calculate('scenario'))
  useEffect(() => {
    if (!dirty && !loadStorage && (!estimateOpen || logisticsEstimate)) return
    const timer = window.setTimeout(recalculate, dirty ? 450 : 0)
    return () => window.clearTimeout(timer)
  }, [dirty, signature, estimateOpen, logisticsEstimate, estimateSource, loadStorage])

  function editPrice(field: PriceField, value: string) {
    setPriceEdits((edits) => setEdit(edits, field, value))
    setTargetField(field)
    setTargetPrice('')
  }

  function minimumConfirmed(amount: Amount) {
    setMinimum(value => Number(value) === Number(amount) ? null : value)
    void refreshLimits()
  }

  function reset() {
    requests.current.sequence++
    setPendingFor(null)
    setAccepted('')
    setManualLogistics(null)
    setMinimum(null)
    setPriceEdits([]); setScenarioEdits([]); setManualCategory(null); setError(null); setCalculation(null)
    if (estimateSource) setLogistics(false)
  }

  const numericTarget = Number(suggestedPrice)
  const comparePrice = suggestedPrice != null && shownPrices.green_price != null && Number.isFinite(numericTarget)
    ? Number(shownPrices.green_price) < numericTarget ? 'is-target-price-higher' : 'is-target-price-lower'
    : undefined
  const marginPercent = result && 'margin_percent' in result ? result.margin_percent as Amount | null : null
  const calculating = pending || dirty && !error

  function scenarioInput(field: string, label: string) {
    const value = numericInput(shownValues[field])
    const display = field.endsWith('_drr') && value !== '' && !scenarioEdits.some((edit) => edit.field === field)
      ? format(value) : value
    return <label className="ue1c-calculator-row" key={field}><span>{label}</span><span className="ue1c-calculator-field">
      <input inputMode="decimal" value={display} placeholder="—"
        onChange={(event) => {
          setError(null)
          setScenarioEdits(setEdit(scenarioEdits, field, event.target.value))
        }} />
    </span></label>
  }

  function priceInput(field: string, label: string) {
    return <label className="ue1c-calculator-row" key={'price-' + field}><span>{label}</span>
      <input inputMode="decimal" value={numericInput(shownPrices[field])} placeholder="—"
        onChange={(event) => setPriceEdits(setEdit(priceEdits, field, event.target.value))} /></label>
  }

  function adCosts(channel: keyof typeof adCostTitles, shortTitle: string) {
    const title = adCostTitles[channel]
    return <div className="ue1c-calculator-row ozon-ad-costs" role="group" aria-label={title}>
      <span>{shortTitle}<button type="button" className="ozon-calculator-help-toggle" aria-label={'Пояснение: ' + title}
        aria-expanded={help === channel} onClick={() => setHelp(channel)}>?</button></span>
      {adCostFields.map(({key, label, unit}) => {
        const field = channel + '_' + key
        const edit = dirty && scenarioEdits.find((item) => item.field === field)
        const value = applied.values[field]
        return <span key={field} className="ue1c-calculator-field">
          <input inputMode="decimal" placeholder="—" aria-label={title + ' · ' + label}
            value={edit ? numericInput(edit.value) : value == null ? '' : decimalInputFormat.format(Number(value))}
            onChange={(event) => setScenarioEdits(setEdit(scenarioEdits, field, event.target.value))} /><b>{unit}</b>
        </span>
      })}
    </div>
  }

  return <section className="ue1c-drawer-section ue1c-calculator">
    <header className="ue1c-calculator-head"><h3>Расчёт чистой прибыли</h3>
      <div className="ozon-inline">
        <label>Подробный расчёт <input type="checkbox" role="switch" checked={expanded} onChange={(event) => setExpanded(event.target.checked)} /></label>
        <button type="button" className="ozon-calculator-help-toggle" aria-expanded={help === 'general'} aria-label="Источники и формулы расчёта"
          onClick={() => setHelp('general')}>?</button>
        <button type="button" className="ue1c-calculator-reset" disabled={pending} onClick={reset}>Сбросить</button>
      </div>
    </header>
    {help && help !== 'general' && <Modal className="ozon-calculator-help" label={adCostTitles[help]} onClose={() => setHelp(null)}>
      <button type="button" className="ue1c-close" aria-label="Закрыть справку" onClick={() => setHelp(null)}>×</button>
      <strong className="ozon-calculator-help-title">{adCostTitles[help]}</strong>
      <p>{drrFormula}</p>
      <p>На штуку = расходы за неделю / ((заказанные штуки − все отменённые штуки) × выкуп / 100).</p>
      <p>Всего — расходы за неделю.</p>
      <p>{advertisingHint}</p>
    </Modal>}
    {help === 'general' && <Modal className="ozon-calculator-help" label="Источники и формулы расчёта" onClose={() => setHelp(null)}>
      <button type="button" className="ue1c-close" aria-label="Закрыть справку" onClick={() => setHelp(null)}>×</button>
      <strong className="ozon-calculator-help-title">Источники и формулы расчёта</strong>
      <section><strong>Цены Ozon</strong>
        {priceFields.map((field) => <p key={field}>{priceLabels[field]} · {format(product.price[field].amount, ' ₽')}
          {' · '}{formatTime(product.price[field].received_at)}{product.price[field].stale ? ' · данные устарели' : ''}</p>)}
      </section>
      <section><strong>Данные 1С</strong>
        <p>{product.details.source_sheet_title || 'Лист не найден'}{product.details.source_row ? ' · строка ' + product.details.source_row : ''}</p>
        <p>Закупка · {format(product.details.purchase_cost, ' ₽')} · ФФ · {format(product.details.fulfillment_cost, ' ₽')}</p>
      </section>
      <section><strong>Исходные начисления FBO на штуку</strong>
        <p>{logisticsHint(product.logistics.snapshot)}</p>
        {product.logistics.stale && <p>Снимок логистики устарел.</p>}
        <p>Хранение · {storageHint(product, storageManual)}</p>
      </section>
      <section><strong>ДРР за 7 завершённых дней</strong><p>{drrFormula}</p><p>{advertisingHint}</p></section>
      <section><strong>Результат</strong>
        <p>Маржа на штуку — цена с учётом акции за вычетом закупки, комиссий, налогов и остальных расходов.</p>
        <p>ROI — маржа на штуку / закупочная стоимость × 100%.</p>
        {result && 'missing' in result && Array.isArray(result.missing) && result.missing.length > 0 &&
          <p>Не хватает данных для расчёта — {result.missing.map(reason).join(', ')}.</p>}
        {quote.error && <Failure error={quote.error} retry={quote.retry} />}
        {category.error && <Failure error={category.error} retry={category.retry} />}
        {tariffs.error && <Failure error={tariffs.error} retry={tariffs.retry} />}
      </section>
    </Modal>}
    <div className="ue1c-calculator-body">
      <fieldset className="ue1c-calculator-inputs ozon-fieldset">
        {priceFields.map((field) => <Fragment key={field}><label className="ue1c-calculator-row">
          <span>{priceLabels[field]}</span><span className="ue1c-calculator-field">
            <input inputMode="decimal" value={numericInput(shownPrices[field])} placeholder="—" className={field === 'green_price' ? comparePrice : undefined}
              onChange={(event) => editPrice(field, event.target.value)} /><b>₽</b>
          </span></label>
          {field === 'seller_price' && <details onToggle={(event) => setLimitsOpen(event.currentTarget.open)}>
            <summary>Минимальная цена Ozon</summary>
            {limits.loading && <Shimmer label="Загружаем цены Ozon" />}
            {limits.error && <Failure error={limits.error} retry={refreshLimits} />}
            {limits.data && !limits.error && <>
              <p>Цена без акций · {format(limits.data.price, ' ' + (limits.data.currency ?? ''))}</p>
              <p>Минимум Ozon · {limits.data.min_price != null && Number(limits.data.min_price) === 0 ? 'Не задан' : format(limits.data.min_price, ' ' + (limits.data.currency ?? ''))}</p>
              {limits.data.min_price == null || limits.data.price == null ? <button type="button" onClick={() => void refreshLimits()}>Повторить загрузку</button> :
                <label>Новый минимум, ₽ <input type="number" step="0.01" min="0.01" disabled={limits.data.currency !== 'RUB' || limits.loading}
                  value={minimum ?? (Number(limits.data.min_price) > 0 ? numericInput(limits.data.min_price) : '')}
                  onChange={(event) => setMinimum(event.target.value)} /></label>}
            </>}
          </details>}
        </Fragment>)}
        {expanded && <>{priceInput('spp_percent', 'СПП, %')}{priceInput('wallet_percent', 'Кошелёк, %')}</>}
        {Object.entries(scenarioFields).filter(([field]) => expanded || compact.includes(field))
          .map(([field, label]) => scenarioInput(field, label))}
      </fieldset>
      <aside className="ue1c-calculator-results">
        <div><span>Чистая прибыль на штуку</span>
          {calculating ? <Shimmer rows={2} label="Пересчитываем маржу" /> : <strong>{format(result?.margin, ' ₽')}<br />{format(marginPercent, '%')}</strong>}</div>
        <div><span>ROI</span>
          {calculating ? <Shimmer label="Пересчитываем ROI" /> : <strong>{format(result?.roi, '%')}</strong>}</div>
        <div><span>Целевая цена</span>
          {quote.loading && <Shimmer label="Загружаем целевую цену" />}
          {quote.data && <button type="button" className="ue1c-ghost-button" disabled={pending || suggestedPrice == null}
            aria-label="Подставить целевую цену с Кошельком и пересчитать"
            onClick={() => editPrice('green_price', numericInput(suggestedPrice))}>{format(suggestedPrice, ' ₽')}</button>}
        </div>
        {expanded && <p>СПП · {format(shownPrices.spp_percent ?? percentDifference(shownPrices.seller_price, shownPrices.black_price), '%')}
          <br />Кошелёк · {format(shownPrices.wallet_percent ?? percentDifference(shownPrices.black_price, shownPrices.green_price), '%')}</p>}
      </aside>
    </div>
    {expanded && <fieldset className="ozon-detail-expenses ozon-fieldset" aria-label="Подробные расходы">
      <div className="ozon-cost-column">
        {adCosts('click', 'Расх. клик')}
        {adCosts('order', 'Расх. заказ')}
        {scenarioInput('team_percent', 'Комиссия компании, %')}
        {scenarioInput('team_amount', marginLabels.team_amount)}
        {priceInput('commission_percent', 'Комиссия Ozon, %')}
        {priceInput('commission_amount', 'Комиссия Ozon, ₽')}
        {scenarioInput('commission_amount', marginLabels.commission_amount)}
        {scenarioInput('storage_amount', 'Хранение на штуку' + (storageLabel ? ' · ' + storageLabel : ''))}
      </div>
      <div className="ozon-cost-column">
        {Object.entries(secondaryCosts).map(([field, label]) => scenarioInput(field, label))}
      </div>
    </fieldset>}
    {expanded && <div className="ozon-extra">
      {(category.loading || tariffs.loading) && <Shimmer label="Загружаем категории Ozon" />}
      {tariffs.data && <>
        <label>Поиск категории <input type="search" value={categorySearch} onChange={(event) => setCategorySearch(event.target.value)} /></label>
        <label>Категория Ozon <select value={tariffId ?? ''} onChange={(event) => setManualCategory(event.target.value || null)}>
          <option value="">Категория не выбрана</option>
          {tariffs.data.items.filter((item) => item.id === tariffId || [item.group, item.category, item.type_name].join(' ').toLocaleLowerCase('ru')
            .includes(categorySearch.trim().toLocaleLowerCase('ru'))).map((item) =>
            <option key={item.id} value={item.id}>{item.group} · {item.category} · {item.type_name}</option>)}
        </select></label>
      </>}
      <button type="button" className="ue1c-ghost-button" aria-expanded={logistics} onClick={() => setLogistics(!logistics)}>Подробная логистика FBO</button>
      {logistics && <Logistics product={product} pending={pending}
        estimate={estimateSource ? {
          volume: estimateSource.volume_l, result: logisticsEstimate,
          overrides: applied.values.new_logistics_overrides, apply: (values) => calculate('scenario', values),
        } : undefined}
        onCalculate={(amount) => setScenarioEdits(setEdit(scenarioEdits, 'logistics_amount', numericInput(amount)))} />}
    </div>}
    {error && <Failure error={error} />}
    <footer className="ue1c-calculator-actions">
      <button type="button" className="ue1c-primary-button" disabled={pending} onClick={() => void calculate('scenario')}>Пересчитать</button>
      <button type="button" className="ue1c-break-even" disabled={pending} onClick={() => void calculate('break-even')}>Цена без убытка</button>
      <button type="button" className="ue1c-save-price" disabled={pending || dirty} aria-expanded={priceSave}
        onClick={() => setPriceSave(true)}>Сохранить цену</button>
    </footer>
    <form className="ozon-inline" onSubmit={(event) => {event.preventDefault(); void calculate('target')}}>
      <label>Подбор цены <select value={target.type} onChange={(event) => setTarget({...target, type: event.target.value})}>
        <option value="roi">ROI, %</option><option value="margin">Маржа, ₽</option><option value="margin_percent">Маржинальность, %</option>
      </select></label>
      <input required aria-label="Целевое значение" inputMode="decimal" value={target.value} onChange={(event) => setTarget({...target, value: event.target.value})} />
      <button className="ue1c-ghost-button" disabled={pending}>Подобрать</button>
    </form>
    <details className="ozon-price-save-history" onToggle={(event) => setPriceHistory(event.currentTarget.open)}>
      <summary>Журнал изменения цен</summary>
      {priceHistory && !priceSave && <Operations endpoint={ozon + '/prices'} product={product} enabled label="" draft={null}
        onMinimumConfirmed={minimumConfirmed} onApplied={onApplied} />}
    </details>
    {priceSave && <Modal className="ozon-price-save-dialog" label="Изменение цены в Ozon" onClose={() => setPriceSave(false)}>
      <header className="ue1c-modal-head"><div><h3>Изменение цены в Ozon</h3><p>{product.name} · {product.article}</p></div>
        <button type="button" className="ue1c-close" aria-label="Закрыть изменение цены" onClick={() => setPriceSave(false)}>×</button>
      </header>
      <div className="ozon-price-form">
        <label>Цена Ozon <select value={targetField} onChange={(event) => {setTargetField(event.target.value as PriceField); setTargetPrice('')}}>
          {priceFields.map((field) => <option key={field} value={field}>{priceLabels[field]}</option>)}</select></label>
        <label>Новое значение <input inputMode="decimal" value={targetPrice} placeholder={numericInput(shownPrices[targetField])}
          onChange={(event) => setTargetPrice(event.target.value)} /></label>
      <Operations endpoint={ozon + '/prices'} product={product} enabled label="Проверить изменение цены"
        draft={Number((targetPrice || shownPrices[targetField] || '').toString().replace(',', '.')) > 0 ? {store: product.store_slug, article: product.article,
          target_field: targetField, target_price: String(targetPrice || shownPrices[targetField]).replace(',', '.'),
          new_min_price: minimum, minimum_only: minimum !== null && !targetPrice &&
            Number(shownPrices.base_price) === Number(product.price.base_price.amount)} : null}
        onMinimumConfirmed={minimumConfirmed} onApplied={() => {setMinimum(null); void refreshLimits(); onApplied()}} />
      </div>
    </Modal>}
  </section>
}

interface LogisticsResult {total: Amount | null; modeled: Amount | null; volume?: {state: string; forward: Amount | null; reverse: Amount | null}}
interface EstimateEditor {
  volume: Amount | null
  result?: LogisticsEstimate | null
  overrides?: LogisticsOverrides | null
  apply: (overrides: LogisticsOverrides) => Promise<boolean | undefined>
}
function Logistics({product, pending, estimate, onCalculate}: {
  product: Detail; pending: boolean; estimate?: EstimateEditor; onCalculate: (amount: Amount | null) => void
}) {
  const options = useResource<{available: boolean; origins: string[]; destinations: string[]}>(
    'logistics-tariffs', estimate ? null : ozon + '/logistics/tariffs',
  )
  const choices = options.data
  const [inputs, setInputs] = useState<Record<string, string>>({})
  const [route, setRoute] = useState({volume_l: '', origin: '', destination: '', return_cluster: ''})
  const [result, setResult] = useState<LogisticsResult | null>(null)
  const [error, setError] = useState<Error | null>(null)
  const [busy, setBusy] = useState(false)
  const initial = estimate ? estimate.result?.inputs : {
    ...product.logistics.snapshot?.inputs,
    buyout_percent: product.calculator?.buyout_percent ?? null,
  }
  const displayedValue = (field: typeof logisticsFields[number]) => {
    const value = initial?.[field]
    return estimate && value != null ? decimalInputFormat.format(Number(value)) : numericInput(value)
  }
  const labels: Record<string, string> = {forward: 'Прямая логистика', reverse: 'Обратная логистика', handling: 'Обработка', last_mile: 'Последняя миля', extra: 'Прочее', markup: 'Надбавка', buyout_percent: 'Выкуп, %'}
  async function submit() {
    if (busy || pending) return
    if (estimate) {
      const overrides = {...estimate.overrides}
      for (const field of logisticsFields) {
        const value = inputs[field]
        if (value === undefined) continue
        if (value.trim()) overrides[field] = value.trim().replace(',', '.')
        else delete overrides[field]
      }
      if (await estimate.apply(overrides)) setInputs({})
      return
    }
    setBusy(true)
    setError(null)
    const values = Object.fromEntries(logisticsFields.map((field) => [field,
      inputs[field] === undefined ? initial?.[field] ?? (field === 'markup' ? 0 : null) : inputs[field].replace(',', '.') || null]))
    const volume = route.volume_l ? {...Object.fromEntries(Object.entries(route).map(([key, value]) => [key, value || null])),
      volume_l: route.volume_l.replace(',', '.'), seller_price: product.price.seller_price.amount} : undefined
    const cohorts = !volume && Object.keys(inputs).every(key => key === 'buyout_percent') ? product.logistics.snapshot?.cohorts : undefined
    const scenario = {...values, volume, cohorts}
    try {
      const result = await write<LogisticsResult>(ozon + '/logistics/calculate', scenario)
      setResult(result)
      onCalculate(result.total)
    } catch (error) {setError(error as Error)}
    finally {setBusy(false)}
  }
  const snapshot = product.logistics.snapshot
  const groups = snapshot?.cohorts
  return <form onSubmit={(event) => {event.preventDefault(); void submit()}}>
    {estimate ? <p>Тарифная оценка · Объём упаковки {format(estimate.volume, ' л')}</p>
      : <p>Логистика по начислениям · {format(snapshot?.actual_per_unit, ' ₽/шт.')}</p>}
    {groups && <p>{logisticsHint(snapshot)}</p>}
    <fieldset className="ozon-fieldset ozon-extra" disabled={busy}>
      {logisticsFields.map((field) => <label key={field}>{labels[field]} <input inputMode="decimal"
        value={inputs[field] ?? displayedValue(field)} onChange={(event) => setInputs({...inputs, [field]: event.target.value})} /></label>)}
      {options.loading && <Shimmer label="Загружаем тарифы перевозки" />}
      {choices?.available && <>
        <label>Объём, л <input inputMode="decimal" value={route.volume_l} onChange={(event) => setRoute({...route, volume_l: event.target.value})} /></label>
        {(['origin', 'destination', 'return_cluster'] as const).map((field) => <label key={field}>
          {{origin: 'Откуда', destination: 'Куда', return_cluster: 'Кластер возврата'}[field]}
          <select value={route[field]} onChange={(event) => setRoute({...route, [field]: event.target.value})}>
            <option value="">Выберите кластер</option>{(field === 'destination' ? choices.destinations : choices.origins).map((value) =>
              <option key={value}>{value}</option>)}</select></label>)}
      </>}
      <button className="ue1c-ghost-button">Оценить логистику</button>
    </fieldset>
    {(busy || estimate && pending) && <Shimmer label="Рассчитываем логистику" />}
    {(error || options.error) && <details>
      <summary aria-label="Подробности расчёта логистики">?</summary>
      {error && <Failure error={error} />}
      {options.error && <Failure error={options.error} retry={options.retry} />}
    </details>}
    {estimate?.result && <p>Логистика по сценарию · {format(estimate.result.total, ' ₽/шт.')}</p>}
    {result && <p>Логистика по сценарию · {format(result.total, ' ₽/шт.')}
      {result.volume && ' · Перевозка ' + format(result.volume.forward, ' ₽') + ' · Возврат ' + format(result.volume.reverse, ' ₽')}</p>}
  </form>
}
