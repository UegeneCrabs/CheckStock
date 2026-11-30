import { useEffect, useEffectEvent, useRef, useState } from 'react'
import { ozon, productUrl, write } from './api'
import type { Amount, Detail, PriceField } from './api'
import { useResource } from './store'
import { Failure, Modal, Shimmer } from './ui'
import { format, formatTime, marginLabels, reason } from './format'
import { Operations } from './Operations'

import { originalCalculation, priceLabels } from './calculation'
import type { Calculation, PriceRequest, Prices, Scenario } from './calculation'

const priceFields = Object.keys(priceLabels) as PriceField[]
const scenarioFields: Record<string, string> = {
  purchase: marginLabels.purchase, fulfillment: marginLabels.fulfillment, commission_amount: marginLabels.commission_amount,
  logistics_amount: marginLabels.logistics_amount, storage_amount: marginLabels.storage_amount,
  orders_count: 'Заказы', buyout_percent: 'Выкуп, %', turnover: 'ТО после отмен', click_spend: 'Реклама CPC',
  click_drr: 'ДРР CPC, %', order_spend: 'Реклама CPO', order_drr: 'ДРР CPO, %', other_spend: 'Прочие расходы на рекламу',
  total_drr: 'Общий ДРР с выкупом, %', advertising_amount: marginLabels.advertising_amount,
  acquiring_percent: 'Эквайринг, %', acquiring_amount: marginLabels.acquiring_amount, team_percent: 'Комиссия компании, %',
  team_amount: marginLabels.team_amount, unallocated_percent: 'Прочие расходы, %', unallocated_amount: marginLabels.unallocated_amount,
  vat_percent: 'НДС, %', vat_amount: marginLabels.vat_amount, usn_percent: 'УСН, %', usn_amount: marginLabels.usn_amount,
}
const compact = ['purchase', 'fulfillment', 'total_drr', 'buyout_percent']
type Edit = {field: string; value: Amount | null}
interface Tariff {id: string; group: string; category: string; type_name: string}
interface Quote {store_slug: string; article: string; target_price: Amount | null}

function numericInput(value: unknown) {
  return typeof value === 'number' || typeof value === 'string' ? String(value) : ''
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
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<Error | null>(null)
  const [priceSave, setPriceSave] = useState(false)
  const [priceHistory, setPriceHistory] = useState(false)
  const [targetField, setTargetField] = useState<PriceField>('base_price')
  const [targetPrice, setTargetPrice] = useState('')
  const [logistics, setLogistics] = useState(false)
  const [help, setHelp] = useState(false)
  const lock = useRef(false)
  const category = useResource<{tariff_id: string | null}>('category', expanded ? productUrl(ozon + '/category', product) : null)
  const tariffs = useResource<{items: Tariff[]; effective_from: string}>('tariffs', expanded ? ozon + '/tariffs' : null)
  const quote = useResource<{rows: Quote[]}>('target-price', productUrl(ozon + '/reports/target-price', product))
  const suggestedPrice = quote.data?.rows.find((item) => item.store_slug === product.store_slug && item.article === product.article)?.target_price
  const applied = calculation ?? original
  const tariffId = manualCategory ?? category.data?.tariff_id ?? undefined
  const dirty = priceEdits.length > 0 || scenarioEdits.length > 0 || manualCategory !== null && manualCategory !== calculation?.prices.tariff_id
  const shownPrices: Prices & Record<string, Amount | null | undefined> = {
    ...applied.prices.values, ...Object.fromEntries(priceEdits.map(({field, value}) => [field, value])),
  }
  const shownValues = {...applied.values, ...Object.fromEntries(scenarioEdits.map(({field, value}) => [field, value]))}
  const result = dirty ? null : applied.values.result ?? product.current_economics

  async function calculate(mode: 'scenario' | 'target' | 'break-even') {
    if (lock.current) return
    lock.current = true
    setPending(true)
    setError(null)
    try {
      const prices: PriceRequest = {...applied.prices, tariff_id: tariffId, product_tariff_id: category.data?.tariff_id ?? undefined}
      const linked = await write<Prices>(ozon + '/prices/calculate', {...prices, initialize: !calculation, edits: priceEdits})
      const edits = [...scenarioEdits]
      if (priceEdits.length || manualCategory !== null || calculation) edits.push(
        {field: 'seller_price', value: linked.seller_price}, {field: 'buyer_price', value: linked.black_price},
        {field: 'wallet_price', value: linked.green_price}, {field: 'commission_amount', value: linked.commission_amount ?? null},
      )
      const values = applied.values
      if (mode === 'target' || mode === 'break-even') {
        const outcome = await write<{values: Scenario; prices: Prices}>(ozon + '/calculator/target', {
          values, edits, prices: {...prices, values: linked},
          target: mode === 'break-even' ? 'margin' : target.type,
          value: mode === 'break-even' ? 0 : target.value.replace(',', '.'),
        })
        setCalculation({values: outcome.values, prices: {...prices, values: outcome.prices}})
      } else {
        const next = await write<Scenario>(ozon + '/calculator/calculate', {values, edits})
        setCalculation({values: next, prices: {...prices, values: linked}})
      }
      setPriceEdits([])
      setScenarioEdits([])
    } catch (error) {setError(error as Error)}
    finally {lock.current = false; setPending(false)}
  }

  const recalculate = useEffectEvent(() => void calculate('scenario'))
  useEffect(() => {
    if (!dirty) return
    const timer = window.setTimeout(recalculate, 450)
    return () => window.clearTimeout(timer)
  }, [dirty, priceEdits, scenarioEdits, manualCategory])

  function editPrice(field: PriceField, value: string) {
    setPriceEdits((edits) => setEdit(edits, field, value))
    setTargetField(field)
    setTargetPrice('')
  }

  function reset() {
    setPriceEdits([]); setScenarioEdits([]); setManualCategory(null); setError(null); setCalculation(null)
  }

  const numericTarget = Number(suggestedPrice)
  const comparePrice = suggestedPrice != null && shownPrices.green_price != null && Number.isFinite(numericTarget)
    ? Number(shownPrices.green_price) < numericTarget ? 'is-target-price-higher' : 'is-target-price-lower'
    : undefined
  const marginPercent = result && 'margin_percent' in result ? result.margin_percent as Amount | null : null
  const calculating = pending || dirty && !error

  return <section className="ue1c-drawer-section ue1c-calculator">
    <header className="ue1c-calculator-head"><h3>Расчёт чистой прибыли</h3>
      <div className="ozon-inline">
        <label>Подробный расчёт <input type="checkbox" role="switch" checked={expanded} onChange={(event) => setExpanded(event.target.checked)} /></label>
        <button type="button" className="ozon-calculator-help-toggle" aria-expanded={help} aria-label="Источники и формулы расчёта"
          onClick={() => setHelp(true)}>?</button>
        <button type="button" className="ue1c-calculator-reset" disabled={pending} onClick={reset}>Сбросить</button>
      </div>
    </header>
    {help && <Modal className="ozon-calculator-help" label="Источники и формулы расчёта" onClose={() => setHelp(false)}>
      <button type="button" className="ue1c-close" aria-label="Закрыть справку" onClick={() => setHelp(false)}>×</button>
      <strong className="ozon-calculator-help-title">Источники и формулы расчёта</strong>
      <section><strong>Цены Ozon</strong>
        {priceFields.map((field) => <p key={field}>{priceLabels[field]} · {format(product.price[field].amount, ' ₽')}
          {' · '}{formatTime(product.price[field].received_at)}{product.price[field].stale ? ' · данные устарели' : ''}</p>)}
      </section>
      <section><strong>Данные 1С</strong>
        <p>{product.details.source_sheet_title || 'Лист не найден'}{product.details.source_row ? ' · строка ' + product.details.source_row : ''}</p>
        <p>Закупка · {format(product.details.purchase_cost, ' ₽')} · ФФ · {format(product.details.fulfillment_cost, ' ₽')}</p>
      </section>
      <section><strong>Результат</strong>
        <p>Маржа на штуку — цена с учётом акции за вычетом закупки, комиссий, налогов и остальных расходов.</p>
        <p>ROI — маржа на штуку / закупочная стоимость × 100%.</p>
      </section>
    </Modal>}
    <div className="ue1c-calculator-body">
      <fieldset className="ue1c-calculator-inputs ozon-fieldset" disabled={pending}>
        {priceFields.map((field) => <label className="ue1c-calculator-row" key={field}>
          <span>{priceLabels[field]}</span><span className="ue1c-calculator-field">
            <input inputMode="decimal" value={numericInput(shownPrices[field])} placeholder="—" className={field === 'green_price' ? comparePrice : undefined}
              title={product.price[field].stale ? 'Цена устарела' : undefined}
              onChange={(event) => editPrice(field, event.target.value)} /><b>₽</b>
          </span></label>)}
        {expanded && ['spp_percent', 'wallet_percent', 'commission_percent', 'commission_amount'].map((field) =>
          <label className="ue1c-calculator-row" key={field}><span>{{spp_percent: 'СПП, %', wallet_percent: 'Кошелёк, %',
            commission_percent: 'Комиссия Ozon, %', commission_amount: 'Комиссия Ozon, ₽'}[field]}</span>
            <input inputMode="decimal" value={numericInput(shownPrices[field])} placeholder="—"
              onChange={(event) => setPriceEdits(setEdit(priceEdits, field, event.target.value))} /></label>)}
        {Object.entries(scenarioFields).filter(([field]) => expanded || compact.includes(field)).map(([field, label]) =>
          <label className="ue1c-calculator-row" key={field}><span>{label}</span><span className="ue1c-calculator-field">
            <input inputMode="decimal" value={numericInput(shownValues[field])} placeholder="—"
              onChange={(event) => setScenarioEdits(setEdit(scenarioEdits, field, event.target.value))} />
          </span></label>)}
      </fieldset>
      <aside className="ue1c-calculator-results">
        <div title="Цена с учётом акции за вычетом закупки, комиссий и расходов"><span>Чистая прибыль на штуку</span>
          {calculating ? <Shimmer rows={2} label="Пересчитываем маржу" /> : <strong>{format(result?.margin, ' ₽')}<br />{format(marginPercent, '%')}</strong>}</div>
        <div title="Чистая прибыль на штуку / закупочная стоимость × 100%"><span>ROI</span>
          {calculating ? <Shimmer label="Пересчитываем ROI" /> : <strong>{format(result?.roi, '%')}</strong>}</div>
        <div><span>Целевая цена</span>
          {quote.loading && <Shimmer label="Загружаем целевую цену" />}
          {quote.data && <button type="button" className="ue1c-ghost-button" disabled={pending || suggestedPrice == null}
            title="Подставить целевую цену с Кошельком и пересчитать"
            onClick={() => editPrice('green_price', numericInput(suggestedPrice))}>{format(suggestedPrice, ' ₽')}</button>}
        </div>
        {result && 'missing' in result && Array.isArray(result.missing) && <p>{result.missing.map(reason).join(', ')}</p>}
        {quote.error && <Failure error={quote.error} retry={quote.retry} />}
        {expanded && <p>СПП · {format(shownPrices.spp_percent ?? percentDifference(shownPrices.seller_price, shownPrices.black_price), '%')}
          <br />Кошелёк · {format(shownPrices.wallet_percent ?? percentDifference(shownPrices.black_price, shownPrices.green_price), '%')}</p>}
      </aside>
    </div>
    {expanded && <div className="ozon-extra">
      {(category.loading || tariffs.loading) && <Shimmer label="Загружаем категории Ozon" />}
      {category.error && <Failure error={category.error} retry={category.retry} />}
      {tariffs.error && <Failure error={tariffs.error} retry={tariffs.retry} />}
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
      {logistics && <Logistics product={product} onCalculate={(amount, scenario) => {
        if (product.new_product_costs) setCalculation({...applied, values: {...applied.values, new_logistics_overrides: scenario}})
        setScenarioEdits(setEdit(scenarioEdits, 'logistics_amount', numericInput(amount)))
      }} />}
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
      {priceHistory && !priceSave && <Operations endpoint={ozon + '/prices'} product={product} enabled label="" draft={null} onApplied={onApplied} />}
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
          target_field: targetField, target_price: String(targetPrice || shownPrices[targetField]).replace(',', '.')} : null}
        onApplied={onApplied} />
      </div>
    </Modal>}
  </section>
}

interface LogisticsResult {total: Amount | null; modeled: Amount | null; volume?: {state: string; forward: Amount | null; reverse: Amount | null}}
function Logistics({product, onCalculate}: {product: Detail; onCalculate: (amount: Amount | null, scenario: object) => void}) {
  const options = useResource<{available: boolean; origins: string[]; destinations: string[]}>('logistics-tariffs', ozon + '/logistics/tariffs')
  const choices = options.data
  const [inputs, setInputs] = useState<Record<string, string>>({})
  const [route, setRoute] = useState({volume_l: '', origin: '', destination: '', return_cluster: ''})
  const [result, setResult] = useState<LogisticsResult | null>(null)
  const [error, setError] = useState<Error | null>(null)
  const [busy, setBusy] = useState(false)
  const initial = product.logistics.snapshot?.inputs
  const source = ['forward', 'reverse', 'handling', 'last_mile', 'extra', 'markup', 'buyout_percent']
  const labels: Record<string, string> = {forward: 'Прямая логистика', reverse: 'Обратная логистика', handling: 'Обработка', last_mile: 'Последняя миля', extra: 'Прочее', markup: 'Надбавка', buyout_percent: 'Выкуп, %'}
  async function submit() {
    if (busy) return
    setBusy(true)
    setError(null)
    const values = Object.fromEntries(source.map((field) => [field,
      inputs[field] === undefined ? initial?.[field] ?? (field === 'markup' ? 0 : null) : inputs[field].replace(',', '.') || null]))
    const volume = route.volume_l ? {...Object.fromEntries(Object.entries(route).map(([key, value]) => [key, value || null])),
      volume_l: route.volume_l.replace(',', '.'), seller_price: product.price.seller_price.amount} : undefined
    const scenario = {...values, volume}
    try {
      const result = await write<LogisticsResult>(ozon + '/logistics/calculate', scenario)
      setResult(result)
      onCalculate(result.total, scenario)
    } catch (error) {setError(error as Error)}
    finally {setBusy(false)}
  }
  return <form onSubmit={(event) => {event.preventDefault(); void submit()}}>
    <p>Фактические начисления · {format(product.logistics.snapshot?.actual_per_unit, ' ₽/шт.')}</p>
    {product.logistics.stale && <p className="ozon-warning">Снимок логистики устарел.</p>}
    <fieldset className="ozon-fieldset ozon-extra" disabled={busy}>
      {source.map((field) => <label key={field}>{labels[field]} <input inputMode="decimal"
        value={inputs[field] ?? numericInput(initial?.[field])} onChange={(event) => setInputs({...inputs, [field]: event.target.value})} /></label>)}
      {options.loading && <Shimmer label="Загружаем тарифы перевозки" />}
      {options.error && <Failure error={options.error} retry={options.retry} />}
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
    {busy && <Shimmer label="Рассчитываем логистику" />}
    {error && <Failure error={error} />}
    {result && <p>Логистика по сценарию · {format(result.total, ' ₽/шт.')}
      {result.volume && ' · Перевозка ' + format(result.volume.forward, ' ₽') + ' · Возврат ' + format(result.volume.reverse, ' ₽')}</p>}
  </form>
}
