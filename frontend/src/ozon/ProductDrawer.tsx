import { useId, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { ozon, productUrl, write } from './api'
import type { Amount, Detail, Product, Result } from './api'
import { useResource } from './store'
import { Calculator } from './Calculator'
import { originalCalculation, originalStorage } from './calculation'
import type { Calculation } from './calculation'
import { OperationResult, Operations } from './Operations'
import { Copy, Failure, Modal, Photo, Shimmer } from './ui'
import { format, formatTime, marginLabels, readPreference, reason, savePreference } from './format'

const tabs = [
  ['economics', 'Экономика'], ['promotions', 'Акции'], ['params', 'Параметры'], ['history', 'История'], ['related', 'Связанные товары'],
] as const
const pausedTabs = tabs.filter(([key]) => key === 'economics' || key === 'history')
type Tab = typeof tabs[number][0]

export function ProductDrawer({product, period, userId, onClose, openProduct}: {
  product: Product; period: string; userId: number; onClose: () => void; openProduct: (article: string) => void
}) {
  const [requestedTab, setTab] = useState<Tab>('economics')
  const [calculation, setCalculation] = useState<Calculation | null>(null)
  const detail = useResource<{product: Detail}>('detail', product.stock_paused ? null
    : productUrl(ozon, product, {...Object.fromEntries(new URLSearchParams(period)), stock: 'all'}))
  const current = detail.data?.product
  const paused = product.stock_paused || current?.stock_paused === true
  const availableTabs = paused ? pausedTabs : tabs
  const tab = availableTabs.some(([key]) => key === requestedTab) ? requestedTab : 'economics'
  return <Modal className="ue1c-drawer is-open ozon-drawer" label={'Карточка товара · ' + product.name} onClose={onClose} sidePanel>
    <header className="ue1c-drawer-head">
      <Photo src={product.image_url} name={product.name} className="ue1c-drawer-thumb" />
      <div><h2>{product.name}</h2><div className="ue1c-drawer-meta">
        <Copy text={product.article} label="Скопировать артикул" /> {product.store_name}
      </div>
      {product.mp_sku && <a className="ue1c-drawer-product-link" href={'https://www.ozon.ru/product/' + encodeURIComponent(product.mp_sku)}
        target="_blank" rel="noopener noreferrer">Открыть товар ↗</a>}</div>
      <button className="ue1c-close" type="button" aria-label="Закрыть" onClick={onClose}>×</button>
    </header>
    <div className="ue1c-drawer-tabs" role="tablist" aria-label="Карточка товара">
      {availableTabs.map(([key, label], index) => <button key={key} type="button" role="tab"
        id={'ozon-tab-' + key} aria-controls="ozon-tab-panel" tabIndex={tab === key ? 0 : -1}
        className={'ue1c-drawer-tab' + (tab === key ? ' is-active' : '')} aria-selected={tab === key}
        onClick={() => setTab(key)}
        onKeyDown={(event) => {
          if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return
          event.preventDefault()
          const step = event.key === 'ArrowLeft' ? -1 : 1
          const next = event.key === 'Home' ? availableTabs[0][0] : event.key === 'End' ? availableTabs.at(-1)?.[0] : availableTabs[(index + step + availableTabs.length) % availableTabs.length][0]
          if (next) {
            setTab(next)
            document.getElementById('ozon-tab-' + next)?.focus()
          }
        }}>{label}</button>)}
    </div>
    <div className="ue1c-drawer-body" id="ozon-tab-panel" role="tabpanel" aria-labelledby={'ozon-tab-' + tab}>
      {detail.loading && !current && <Shimmer rows={10} label="Загружаем карточку товара" />}
      {detail.error && <Failure error={detail.error} retry={detail.retry} />}
      {paused && tab === 'economics' && <p className="ue1c-placeholder-note">Остатки FBO, FBS и фулфилмента равны нулю. Расчёты возобновятся при поступлении товара.</p>}
      {current && !paused && <>
        <div hidden={tab !== 'economics'}>
          <Calculator product={current} calculation={calculation} setCalculation={setCalculation} onApplied={() => void detail.retry()} />
        </div>
        {tab === 'params' && <Parameters product={current} />}
        {tab === 'related' && <Related product={current} openProduct={openProduct} />}
        {tab === 'promotions' && <Promotions product={current} calculation={calculation ?? originalCalculation(current)}
          onApplied={() => void detail.retry()} />}
      </>}
      {(paused || current) && <div hidden={tab !== 'economics' && tab !== 'history'}>
        <History product={current ?? product} userId={userId} />
      </div>}
    </div>
  </Modal>
}

function Parameters({product}: {product: Detail}) {
  return <section className="ue1c-parameter-groups"><h3>Параметры расчёта</h3>
    <div className="ue1c-parameter-group"><h4>Товар и данные 1С</h4><div className="ue1c-parameter-grid">
      {[
        ['Артикул', product.article], ['SKU', product.mp_sku], ['Баркод', product.barcode], ['Кабинет', product.store_name],
        ['Менеджер', product.manager], ['Тег', product.tag], ['Себестоимость', product.details.purchase_cost],
        ['Затраты ФФ', product.details.fulfillment_cost], ['Комиссия компании, %', product.details.team_commission_percent],
        ['Лист 1С', product.details.source_sheet_title], ['Строка 1С', product.details.source_row],
        ['Обновление 1С', product.details.source_synced_at], ['Целевой ДРР, %', product.cabinet?.target_drr_percent],
        ['Целевой ROI, %', product.cabinet?.target_roi_percent], ['Хранение, ₽/шт.', originalStorage(product)],
      ].map(([label, value]) => <div className="ue1c-parameter" key={label}><span>{label}</span><strong>{format(value)}</strong></div>)}
    </div></div>
    {product.current_economics.calculation && <div className="ue1c-parameter-group"><h4>Параметры сегодняшнего расчёта</h4>
      {product.current_economics.calculation.issues?.includes('storage_estimated') && <p>{reason('storage_estimated')}</p>}
      <div className="ue1c-parameter-grid">{Object.entries(product.current_economics.calculation.inputs).map(([key, value]) =>
        <div className="ue1c-parameter" key={key}><span>{marginLabels[key] ?? key}</span><strong>{format(value, ' ₽')}</strong></div>)}</div></div>}
  </section>
}

interface HistoryDay {
  date: string; orders_count: number | null; sales_units: number | null; turnover_rub: Amount | null; advertising_rub: Amount | null
  drr_percent: number | null; stock_units: number | null; price_with_spp_rub: Amount | null; margin_rub: Amount | null
  coinvest_percent: Amount | null; partial_fields: string[]; stale_fields: string[]
  buyout_formula_version?: number; card_views: number | null; total_views: number | null; carts: number | null
  search_position: number | null; cart_conversion: number | null; ad_ctr: number | null
  margin_percent: Amount | null; supplier_price: Amount | null; order_price: Amount | null
  logistics_estimated?: boolean
  storage_estimated?: boolean
}
interface HistoryData {today: string; period_from: string; period_to: string; days: HistoryDay[]}
const barSeries = [
  ['orders', 'orders_count', 'Заказы API', 'шт.'],
  ['sales', 'sales_units', 'Продажи API', 'шт.'],
] as const
const optionalSeries = [
  ['card_views', 'card_views', 'Показы карточки', ''],
  ['total_views', 'total_views', 'Показы всего', ''],
  ['carts', 'carts', 'В корзину всего', 'шт.'],
  ['search_position', 'search_position', 'Позиция в поиске и категории', ''],
  ['cart_conversion', 'cart_conversion', 'Конверсия из карточки в корзину', '%'],
  ['ad_ctr', 'ad_ctr', 'CTR рекламный', '%'],
  ['margin_percent', 'margin_percent', 'Факт. маржа', '%'],
  ['supplier_price', 'supplier_price', 'Цена поставщика', '₽'],
  ['order_price', 'order_price', 'Цена заказа', '₽'],
  ['stock', 'stock_units', 'Остатки', 'шт.'],
  ['margin', 'margin_rub', 'Прибыль', '₽'],
  ['ads', 'advertising_rub', 'Реклама', '₽'],
  ['drr', 'drr_percent', 'ДРР с выкупом', '%'],
  ['price', 'price_with_spp_rub', 'Цена с СПП', '₽'],
  ['coinvest', 'coinvest_percent', 'Соинвест Ozon', '%'],
] as const
const series = [...barSeries, ...optionalSeries] as const
const historyQuality: Record<string, string> = {card_views: 'funnel', total_views: 'funnel', carts: 'funnel',
  search_position: 'funnel', cart_conversion: 'funnel', order_price: 'orders', margin_percent: 'margin'}
type BarKey = typeof barSeries[number][1]
type Series = typeof optionalSeries[number][0]
interface ChartPreference {days: number; bars: BarKey[]; series: Series[]; compare: boolean; priceSeriesVersion: 1}
interface ChartLine {key: string; unit: string; values: (Amount | null | undefined)[]}
interface ChartScale {min: number; max: number}
interface UnitChartLayout {
  left: number; right: number; top: number; bottom: number; width: number; minWidth: number
  axis: ChartScale | null; lineScales: Record<string, ChartScale>
}

declare global {
  interface Window {
    OzonHistoryBars: {
      layout: (days: HistoryDay[], bars: BarKey[], lines: ChartLine[], height?: number) => UnitChartLayout
      defaultHeight: number
      bindHeightHandle: (handle: HTMLElement, plot: HTMLElement, onHeight: (height: number) => void) => void
      draw: (group: SVGGElement, days: HistoryDay[], bounds: UnitChartLayout) => void
      y: (bounds: UnitChartLayout, value: Amount, scale: ChartScale) => number
    }
  }
}

function HistoryBars({days, bounds}: {days: HistoryDay[]; bounds: UnitChartLayout}) {
  const group = useRef<SVGGElement>(null)
  useLayoutEffect(() => {
    if (group.current) window.OzonHistoryBars.draw(group.current, days, bounds)
  }, [days, bounds])
  return <g ref={group} />
}

function weekEarlier(date: string) {
  const day = new Date(date + 'T00:00:00Z')
  day.setUTCDate(day.getUTCDate() - 7)
  return day.toISOString().slice(0, 10)
}

function History({product, userId}: {product: Product; userId: number}) {
  const key = 'checkstock.unit-economics-ozon.chart.' + userId
  const [prefs, setPrefs] = useState<ChartPreference>(() => {
    const saved = readPreference<Partial<ChartPreference>>(key, {})
    const enabled = Array.isArray(saved.series) ? saved.series.filter((key) => optionalSeries.some(([name]) => key === name)) : []
    if (Array.isArray(saved.series) && saved.priceSeriesVersion !== 1 && !enabled.includes('price')) enabled.push('price')
    return {days: [7, 14, 30].includes(saved.days ?? 0) ? saved.days ?? 14 : 14,
      bars: barSeries.map(([, field]) => field).filter(field => !Array.isArray(saved.bars) || saved.bars.includes(field)),
      series: enabled, compare: saved.compare === true, priceSeriesVersion: 1}
  })
  const [focusedDay, setFocusedDay] = useState<string | null>(null)
  const [parametersOpen, setParametersOpen] = useState(false)
  const [chartHeight, setChartHeight] = useState(window.OzonHistoryBars.defaultHeight)
  const plotId = useId()
  const plot = useRef<HTMLDivElement>(null)
  const heightHandle = useRef<HTMLDivElement>(null)
  const data = useResource<HistoryData>('history', productUrl(ozon + '/history', product, {days: prefs.days}))
  const index = useMemo(() => new Map(data.data?.days.map((day) => [day.date, day])), [data.data])
  const visible = useMemo(() => {
    const history = data.data
    return history?.days.filter((day) => day.date >= history.period_from && day.date <= history.period_to) ?? []
  }, [data.data])
  const available = (field: typeof series[number][1]) => visible.some((item) => item[field] != null)
  const comparable = visible.some((item) => index.get(weekEarlier(item.date))?.orders_count != null)
  const compare = prefs.compare && comparable
  const lines = useMemo(() => {
    const result: ChartLine[] = optionalSeries.filter(([id]) => prefs.series.includes(id))
      .map(([id, field, , unit]) => ({key: id, unit, values: visible.map(day => day[field])}))
    if (compare) result.push({key: 'previous_orders', unit: 'шт.', values: visible.map(day => index.get(weekEarlier(day.date))?.orders_count)})
    return result
  }, [visible, prefs.series, compare, index])
  const selected = visible.find((day) => day.date === focusedDay)
  const unitsBounds = useMemo(() => window.OzonHistoryBars.layout(visible, prefs.bars, lines, chartHeight), [visible, prefs.bars, lines, chartHeight])
  const hasPlot = Boolean(unitsBounds.axis)
  useLayoutEffect(() => {
    if (plot.current && heightHandle.current) window.OzonHistoryBars.bindHeightHandle(heightHandle.current, plot.current, setChartHeight)
  }, [hasPlot])
  const {left, bottom} = unitsBounds
  const plotWidth = unitsBounds.right - left
  const step = plotWidth / Math.max(1, visible.length)
  const x = (i: number) => left + (i + .5) * step
  function update(next: ChartPreference) {
    setPrefs(next)
    savePreference(key, next)
  }

  return <section className="ue1c-drawer-section ue1c-calculator ozon-history"><header className="ue1c-calculator-head">
    <h3>Динамика за {prefs.days} дней</h3>
    <div className="ozon-history-periods" role="group" aria-label="Период графика Ozon">
      <button type="button" aria-expanded={parametersOpen} onClick={() => setParametersOpen(!parametersOpen)}>Параметры</button>
      {[7, 14, 30].map((days) => <button key={days} type="button" aria-pressed={prefs.days === days}
        onClick={() => {setFocusedDay(null); update({...prefs, days})}}>{days} дней</button>)}
    </div>
  </header>
    <div className="ue1c-chart-card">
      {parametersOpen && <div className="ue1c-chart-controls" aria-label="Показатели графика">
        {barSeries.map(([id, field, label]) => <label className={'is-' + id} key={id}><input type="checkbox" checked={prefs.bars.includes(field)}
          onChange={event => update({...prefs, bars: event.target.checked
            ? [...prefs.bars, field] : prefs.bars.filter(key => key !== field)})} />{label}</label>)}
        {optionalSeries.map(([id, field, label]) => <label className={'is-' + id} key={id}><input type="checkbox" checked={prefs.series.includes(id) && available(field)}
          disabled={!available(field)} onChange={(event) => update({...prefs, series: event.target.checked
            ? [...prefs.series, id] : prefs.series.filter((key) => key !== id)})} />{label}</label>)}
        <label className="is-previous"><input type="checkbox" checked={compare} disabled={!comparable}
          onChange={(event) => update({...prefs, compare: event.target.checked})} />Заказы неделей ранее</label>
      </div>}
      {data.loading && !data.data && <Shimmer rows={7} label="Загружаем историю" />}
      {data.error && <Failure error={data.error} retry={data.retry} />}
      {data.data && <>
        {unitsBounds.axis && <div className="oz-history-plot" ref={plot} id={plotId}><svg viewBox={'0 0 ' + unitsBounds.width + ' ' + (bottom + 30)} style={{minWidth: unitsBounds.minWidth}} role="group" aria-label={'Динамика товара за ' + prefs.days + ' дней'} onMouseLeave={() => setFocusedDay(null)}>
          <HistoryBars days={visible} bounds={unitsBounds} />
          {lines.map(({key, values}) => {
            const id = key === 'previous_orders' ? 'previous' : key
            const y = (value: Amount) => window.OzonHistoryBars.y(unitsBounds, value, unitsBounds.lineScales[key])
            return <g key={id}>
              {values.map((value, i) => {
                if (value == null) return null
                const prior = values[i - 1]
                return <g key={visible[i].date}>
                  {prior != null && <line className={'ue1c-chart-line is-' + id} x1={x(i - 1)} x2={x(i)} y1={y(prior)} y2={y(value)} />}
                  <circle className={'ue1c-chart-point is-' + id} cx={x(i)} cy={y(value)} r="2" />
                </g>
              })}
            </g>
          })}
          {visible.map((day, i) => <g key={day.date}>
            {(visible.length <= 14 || i % 3 === 0 || i === visible.length - 1) && <text className="ue1c-chart-x"
              x={left + (i + .5) * step} y={bottom + 21} textAnchor="middle">{day.date.slice(8)}</text>}
            <rect className="ue1c-chart-hit" x={left + i * step} y={unitsBounds.top} width={step} height={bottom - unitsBounds.top}
              tabIndex={0} aria-label={day.date} onMouseEnter={() => setFocusedDay(day.date)}
              onFocus={() => setFocusedDay(day.date)} onBlur={() => setFocusedDay(null)} />
          </g>)}
        </svg></div>}
        {unitsBounds.axis && <div className="oz-history-resize" ref={heightHandle} />}
        {unitsBounds.axis && selected && <div className="ozon-chart-values"><strong>{selected.date}</strong>{series.filter(([key, field]) =>
          field === 'orders_count' || field === 'sales_units' ? prefs.bars.includes(field) : lines.some(line => line.key === key)).map(([key, field, label, unit]) =>
          <span key={key}>{label} · {format(selected[field], ' ' + unit)}{selected.partial_fields.includes(historyQuality[key] ?? key) ? ' · неполные данные' : ''}
            {selected.stale_fields.includes(historyQuality[key] ?? key) ? ' · данные устарели' : ''}
            {(key === 'margin_percent' || key === 'margin') && selected[field] != null && <>
              {selected.logistics_estimated && ' · тарифная оценка логистики'}
              {selected.storage_estimated && ' · ' + reason('storage_estimated').toLocaleLowerCase('ru')}
            </>}
            {key === 'drr' && selected.buyout_formula_version === 2 ? ' · выкуп с учётом всех отмен' : ''}</span>)}
          {compare && <span>Заказы неделей ранее · {format(index.get(weekEarlier(selected.date))?.orders_count, ' шт.')}</span>}
        </div>}
        {!unitsBounds.axis && <p>{prefs.bars.length || prefs.series.length || prefs.compare ? 'Данных для выбранных показателей пока нет.' : 'Выберите показатели графика.'}</p>}
        <details><summary>Данные по дням</summary><table className="ozon-detail-table">
          <thead><tr><th>Дата</th>{series.map(([key, , label]) => <th key={key}>{label}</th>)}</tr></thead>
          <tbody>{visible.map((day) => <tr key={day.date}><th scope="row">{day.date}</th>{series.map(([key, field]) =>
            <td key={key}>{format(day[field])}</td>)}</tr>)}</tbody>
        </table></details>
      </>}
    </div>
  </section>
}



function Related({product, openProduct}: {product: Product; openProduct: (article: string) => void}) {
  const related = useResource<{items: {article: string; name: string; image_url: string | null}[]; complete: boolean}>('related', productUrl(ozon + '/related', product))
  return <section className="ue1c-glued-products"><h3>Связанные товары Ozon</h3>
    {related.loading && !related.data && <Shimmer rows={4} label="Загружаем связанные товары" />}
    {related.error && <Failure error={related.error} retry={related.retry} />}
    {related.data && <>
      {!related.data.complete && <p className="ozon-warning">Ozon вернул неполный список связанных товаров.</p>}
      {!related.data.items.length && <p>Связанные товары не найдены.</p>}
      <ul className="ozon-related">{related.data.items.map((item) =>
        <li key={item.article}><Photo src={item.image_url} className="ue1c-product-thumb" />
          <button type="button" className="ue1c-product-name" onClick={() => openProduct(item.article)}>{item.name}</button>
          <Copy text={item.article} label="Скопировать артикул" /></li>)}</ul>
    </>}
  </section>
}

type Money = {amount: Amount; currency: string}
interface Promotion {
  action: {id: number; title: string; date_start: string | null; date_end: string | null; freeze_date: string | null}
  status: 'participating' | 'candidate' | 'unknown'
  product: {price: Money | null; action_price: Money | null; max_action_price: Money | null; stock: number | null; min_stock: number | null} | null
}

function Promotions({product, calculation, onApplied}: {product: Detail; calculation: Calculation; onApplied: () => void}) {
  const promotions = useResource<{items: Promotion[]; complete: boolean; checked_at: string}>('promotions', productUrl(ozon + '/promotions', product))
  const [id, setId] = useState<number | null>(null)
  const selected = promotions.data?.items.find((item) => item.action.id === id)
  const items = promotions.data?.items ?? []
  const dates = items.flatMap(({action}) => [action.date_start, action.date_end]).filter((value): value is string => value !== null)
    .map((value) => Date.parse(value)).filter(Number.isFinite)
  const start = Math.min(...dates)
  const end = Math.max(...dates)
  return <section className="ozon-promotions"><h3>Акции Ozon</h3>
    {promotions.loading && !promotions.data && <Shimmer rows={5} label="Загружаем акции Ozon" />}
    {promotions.error && <Failure error={promotions.error} retry={promotions.retry} />}
    {promotions.data && <>
      <p>Проверено {formatTime(promotions.data.checked_at)}</p>
      {!promotions.data.complete && <p className="ozon-warning">Данные Ozon о доступных акциях неполные.</p>}
      {!items.length && <p>Акции для товара не найдены.</p>}
      {end > start && <div className="ozon-promotion-timeline" aria-label="Сроки акций">
        {items.filter((item) => item.action.date_start && item.action.date_end).map(({action, status}) => {
          const left = (Date.parse(action.date_start ?? '') - start) / (end - start) * 100
          const width = (Date.parse(action.date_end ?? '') - Date.parse(action.date_start ?? '')) / (end - start) * 100
          return <button key={action.id} type="button" title={action.title} aria-label={action.title} onClick={() => setId(action.id)}>
            <span>{action.title}</span><i className={status} style={{marginLeft: left + '%', width: Math.max(1, width) + '%'}} /></button>
        })}
      </div>}
      <table className="ozon-detail-table"><thead><tr><th>Акция</th><th>Участие</th><th>Цена акции</th><th>Предел</th><th>Окончание</th></tr></thead><tbody>
        {items.map((item) => <tr key={item.action.id}><th scope="row">
          <button className="ue1c-product-name" type="button" onClick={() => setId(item.action.id)}>{item.action.title}</button></th>
          <td>{item.status === 'participating' ? 'Участвует' : item.status === 'candidate' ? 'Доступна' : 'Не определено'}</td>
          <td>{format(item.product?.action_price?.amount, ' ₽')}</td><td>{format(item.product?.max_action_price?.amount, ' ₽')}</td>
          <td>{item.action.date_end ? formatTime(item.action.date_end) : '—'}</td></tr>)}
      </tbody></table>
      {selected && <PromotionDetails key={selected.action.id} item={selected} product={product} calculation={calculation}
        onApplied={() => {void promotions.retry(); onApplied()}} />}
      {!selected && <Operations endpoint={ozon + '/promotions/entry'} product={product} draft={null} enabled label="" onApplied={onApplied} />}
    </>}
  </section>
}

function PromotionDetails({item, product, calculation, onApplied}: {item: Promotion; product: Detail; calculation: Calculation; onApplied: () => void}) {
  const priceData = item.product?.action_price ?? item.product?.max_action_price ?? item.product?.price
  const [price, setPrice] = useState(String(priceData?.amount ?? ''))
  const [stock, setStock] = useState('')
  const [preview, setPreview] = useState<{result: Result; boost_percent: Amount | null; eligible: boolean | null} | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<Error | null>(null)
  const amount = price.trim().replace(',', '.')
  const valid = Number(amount) > 0
  const scenario = {price: amount, currency: priceData?.currency ?? 'RUB', values: calculation.values, prices: calculation.prices}

  async function calculate() {
    if (!valid || !item.product || busy) return
    setBusy(true); setError(null); setPreview(null)
    try {setPreview(await write(productUrl(ozon + '/promotions/calculate', product), {...scenario, product: item.product}))}
    catch (error) {setError(error as Error)}
    finally {setBusy(false)}
  }

  return <section className="ozon-preview">
    <h4>{item.action.title}</h4>
    <p>{formatTime(item.action.date_start)} — {formatTime(item.action.date_end)}
      {item.action.freeze_date && ' · Фиксация ' + formatTime(item.action.freeze_date)}</p>
    {item.product && <><p>Остаток · {format(item.product.stock)} · минимум · {format(item.product.min_stock)}</p>
      <div className="ozon-inline"><label>Цена акции <input inputMode="decimal" value={price} disabled={busy}
        onChange={(event) => {setPrice(event.target.value); setPreview(null)}} /></label>
        <label>Количество <input type="number" min="1" step="1" value={stock} onChange={(event) => setStock(event.target.value)} /></label>
        <button type="button" className="ue1c-ghost-button" disabled={!valid || busy} onClick={() => void calculate()}>Рассчитать экономику акции</button>
      </div></>}
    {busy && <Shimmer label="Рассчитываем экономику акции" />}
    {error && <Failure error={error} />}
    {preview && <><OperationResult result={preview.result} />
      <p>Бустинг · {format(preview.boost_percent, '%')} · {preview.eligible === null ? 'Условия не определены' : preview.eligible ? 'Условия цены выполнены' : 'Цена не соответствует условиям'}</p></>}
    <Operations endpoint={ozon + '/promotions/entry'} product={product} enabled label="Проверить вступление в акцию"
      draft={item.status === 'candidate' && valid && (!stock || Number.isInteger(Number(stock)) && Number(stock) > 0) ? {
        ...scenario, store: product.store_slug, article: product.article, action_id: item.action.id, stock: stock ? Number(stock) : null,
      } : null} onApplied={onApplied} />
  </section>
}
