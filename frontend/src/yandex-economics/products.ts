import type { Amount, Calculation, Catalog, Current, PeriodCoverage, Stock, Store, Turnover } from './api'
import { productKey } from './api'
import { format as formatNumber } from '../unit-economics/format'

export type Product = {
  key: string
  article: string
  title: string
  store: string
  storeSlug: string
  image: string | null
  barcode: string
  rating: string
  reviews: string
  isNew: boolean | null
  metrics: Record<string, string[]>
  issues: Record<string, (string | undefined)[]>
  turnover: Amount
  calculation?: Calculation
  stock?: Stock
  catalog?: Catalog
}

const parameterLabels: Record<string, string> = {
  seller_price: 'цена продавца', buyer_price: 'цена покупателя', purchase_price: 'закупочная цена',
  fulfillment_cost: 'фулфилмент', buyout_percent: 'процент выкупа',
  commission_percent: 'комиссия маркетплейса', payment_acceptance: 'приём платежа', acquiring_percent: 'эквайринг',
  company_commission_percent: 'комиссия компании', vat_percent: 'ставка НДС', usn_percent: 'ставка УСН',
  loss_percent: 'процент потерь', disposal_cost: 'утилизация', logistics_total: 'логистика на один выкуп',
  delivery_cost: 'доставка', middle_mile: 'средняя миля', transit_cost: 'транзит', logistics_returns: 'возвраты',
  return_cost: 'обратная доставка', repeat_delivery: 'повторная доставка', orders_count: 'число заказов',
  advertising_spend: 'расходы на рекламу', advertising_per_buyout: 'реклама на выкуп', plan_drr: 'плановый ДРР',
  snapshot: 'дневной снимок параметров',
}

export function numeric(value: Amount | undefined) {
  if (value == null || value === '') return null
  const parsed = Number(value)
  return Number.isFinite(parsed) ? parsed : null
}

export function format(value: Amount | undefined, unit = '', partial = false) {
  const amount = numeric(value)
  if (amount === null) return '—'
  const suffix = unit === '%' ? '%' : unit ? ' ' + unit : ''
  return (partial ? '≥ ' : '') + formatNumber(amount, suffix, unit === '₽' ? 'money' : 'auto')
}

function compareKey(a: string, b: string) {
  return a < b ? -1 : Number(a > b)
}

function byTurnover(a: Turnover, b: Turnover) {
  const left = numeric(a.turnover)
  const right = numeric(b.turnover)
  return (left !== null && right !== null ? right - left : Number(left === null) - Number(right === null))
    || compareKey(a.store_slug, b.store_slug) || compareKey(a.product_key, b.product_key)
}

export function combine(turnovers: Turnover[], calculations: Calculation[], catalog: Catalog[], stock: Stock[], stores: Store[]): Product[] {
  const calculationsByKey = new Map(calculations.map(item => [productKey(item), item]))
  const catalogByKey = new Map(catalog.map(item => [productKey(item), item]))
  const stockByKey = new Map(stock.map(item => [productKey(item), item]))
  const names = new Map(stores.map(store => [store.slug, store.name]))
  return turnovers.toSorted(byTurnover).map(({store_slug, product_key, turnover, turnover_coverage}) => {
    const key = productKey({store_slug, article: product_key})
    const calculation = calculationsByKey.get(key)
    const entry = catalogByKey.get(key)
    const quantities = stockByKey.get(key)
    const { current_economics: now, economics_7d: actual, advertising: ads } = calculation ?? {}
    const periodIssue = periodDiagnostic(actual?.coverage)
    const tag = entry?.tag_data
    return {
      key, article: product_key, calculation, catalog: entry, stock: quantities, turnover,
      storeSlug: store_slug,
      title: entry?.name || quantities?.name || product_key,
      store: names.get(store_slug) ?? entry?.store_name ?? store_slug,
      image: entry?.image_url || null,
      barcode: entry?.barcode || quantities?.barcode || '—',
      rating: format(entry?.rating),
      reviews: format(entry?.reviews_count),
      isNew: entry?.is_new ?? null,
      issues: {
        current: [currentDiagnostic(now, 'margin'), currentDiagnostic(now, 'roi')],
        actual: [diagnostic(turnover_coverage?.complete), periodIssue, periodIssue, diagnostic(ads?.drr_coverage?.complete)],
        advertising: [diagnostic(ads?.drr_coverage?.complete),
          ...Array<string | undefined>(3).fill(diagnostic(ads?.coverage?.complete))],
        stock: [undefined, undefined, undefined, undefined, diagnostic(calculation?.stock?.coverage?.complete),
          diagnostic(!quantities?.inbound_partial, quantities?.inbound_message ? [quantities.inbound_message] : undefined),
          quantities?.sellable == null ? 'Доступный остаток неизвестен.' : undefined],
      },
      metrics: {
        current: [format(now?.margin, '₽'), format(now?.roi, '%')],
        actual: [format(turnover, '₽'), format(actual?.margin, '₽'), format(actual?.roi, '%'), format(ads?.delivered)],
        advertising: [format(ads?.drr, '%'), format(ads?.spend, '₽'), format(ads?.ctr, '%'), format(ads?.cpc, '₽')],
        tag: [format(tag?.goal_week), format(tag?.goal_day), tag?.status || '—', String(tag?.ends ?? '—'),
          tag?.code || '—', format(tag?.fact), format(tag?.plan)],
        stock: [format(quantities?.total), format(quantities?.fbs), format(quantities?.fbo),
          format(quantities?.fulfillment), format(calculation?.stock?.days),
          format(quantities?.inbound, '', quantities?.inbound_partial), format(quantities?.sellable)],
      },
    }
  })
}

function diagnostic(complete: boolean | undefined, messages?: string[]) {
  return complete === false ? messages?.join('\n') || 'Неполные данные.' : undefined
}

function currentDiagnostic(economics: Current | undefined, metric: 'margin' | 'roi') {
  const reasons = economics?.issues?.[metric]
  return reasons?.join('\n') || diagnostic(economics?.complete, reasons ?? economics?.messages)
}

function periodDiagnostic(coverage: PeriodCoverage | undefined) {
  if (!coverage || coverage.complete) return undefined
  const messages = Object.entries(coverage.missing_parameters).map(([day, keys]) => {
    const reasons = keys.map(key => `${Object.hasOwn(parameterLabels, key) ? parameterLabels[key] : key} за ${day}`)
    return 'Не учтены / неизвестны: ' + reasons.join(', ')
  })
  if (coverage.unavailable_dates.length) {
    messages.push('В сумму не вошли дни без основы расчёта: ' + coverage.unavailable_dates.join(', '))
  }
  return diagnostic(coverage.complete, messages)
}

function bought(row: Current) {
  const expected = numeric(row.expected_buyouts)
  const orders = numeric(row.orders)
  const buyout = numeric(row.buyout_percent)
  return expected ?? (orders === null || buyout === null ? null : orders * buyout / 100)
}

function dayProfit(row: Current) {
  const saved = numeric(row.day_profit)
  if (saved !== null) return saved
  const margin = Number(row.margin)
  return numeric(row.orders) === 0 && Number(row.advertising_spend) > 0 ? margin : margin * Number(bought(row))
}

function dayPurchase(row: Current) {
  if (row.day_purchase_value !== undefined) return numeric(row.day_purchase_value)
  const expected = bought(row)
  if (expected === 0) return 0
  const purchase = numeric(row.purchase_value)
  return purchase === null || expected === null ? null : purchase * expected
}

function sum<T>(rows: T[], get: (row: T) => Amount | undefined) {
  const values = rows.map(row => numeric(get(row))).filter(value => value !== null)
  return values.length ? values.reduce((result, value) => result + value, 0) : null
}

function ratio<T>(rows: T[], top: (row: T) => Amount | undefined, bottom: (row: T) => Amount | undefined, factor = 1) {
  const numerator = sum(rows, top)
  const denominator = sum(rows, bottom)
  return numerator !== null && denominator && denominator > 0 ? numerator / denominator * factor : null
}

function drr(rows: Product[]) {
  const ads = rows.map(row => row.calculation?.advertising).filter(row => row && numeric(row.sales_spend) !== null)
  if (!ads.length) return null
  const active = ([
    ['sales_spend', 'sales_revenue', 'sales_drr'],
    ['impression_spend', 'impressions_order_basis', 'impressions_drr'],
  ] as const).filter(([cost]) => sum(ads, row => row?.[cost]))
  const groups = active.map(([cost, basis, rate]) => {
    if (ads.some(row => numeric(row?.[rate]) === null)) return null
    const value = ratio(ads, row => row?.[cost], row => row?.[basis], 100)
    return value === null ? null : Math.round(value * 100) / 100
  })
  return groups.some(value => value === null) ? null : (sum(groups, value => value) ?? 0) / (groups.length || 1)
}

export function totals(rows: Product[]): Record<string, string[]> {
  const current = rows.map(row => row.calculation?.current_economics)
    .filter((row): row is Current => Boolean(row && (numeric(row.day_profit) !== null ||
      [row.margin, row.orders, row.buyout_percent].every(value => numeric(value) !== null))))
  const actual = rows.map(row => row.calculation?.economics_7d)
  const profit = actual.filter(row => numeric(row?.margin) !== null)
  const periodPurchase = (row: typeof actual[number]) =>
    row?.roi_purchase_value === undefined ? row?.purchase_value : row.roi_purchase_value
  const ads = rows.map(row => row.calculation?.advertising)
  const traffic = ads.filter(row => row && [row.clicks, row.impressions, row.spend].every(value => numeric(value) !== null))
  const demand = rows.filter(row => numeric(row.stock?.total) !== null && numeric(row.calculation?.stock?.orders_21d) !== null)
  const incompleteInbound = rows.some(row => row.stock?.inbound_partial || numeric(row.stock?.inbound) === null)
  return {
    current: [
      format(ratio(current, dayProfit, bought), '₽'),
      format(current.every(row => dayPurchase(row) !== null)
        ? ratio(current, dayProfit, dayPurchase, 100) : null, '%'),
    ],
    actual: [
      format(sum(rows, row => row.turnover), '₽'),
      format(sum(profit, row => row?.margin), '₽'),
      format(profit.every(row => numeric(periodPurchase(row)) !== null)
        ? ratio(profit, row => row?.margin, periodPurchase, 100) : null, '%'),
      format(sum(ads, row => row?.delivered)),
    ],
    advertising: [
      format(drr(rows), '%'),
      format(sum(ads, row => row?.spend), '₽'),
      format(ratio(traffic, row => row?.clicks, row => row?.impressions, 100), '%'),
      format(ratio(traffic, row => row?.spend, row => row?.clicks), '₽'),
    ],
    tag: [
      format(sum(rows, row => row.catalog?.tag_data?.goal_week)),
      format(sum(rows, row => row.catalog?.tag_data?.goal_day)), '—', '—', '—',
      format(sum(rows, row => row.catalog?.tag_data?.fact)), format(sum(rows, row => row.catalog?.tag_data?.plan)),
    ],
    stock: [
      format(sum(rows, row => row.stock?.total)), format(sum(rows, row => row.stock?.fbs)),
      format(sum(rows, row => row.stock?.fbo)), format(sum(rows, row => row.stock?.fulfillment)),
      format(ratio(demand, row => row.stock?.total, row => row.calculation?.stock?.average_daily_orders ?? 0)),
      format(sum(rows, row => row.stock?.inbound), '', incompleteInbound),
      format(sum(rows, row => row.stock?.sellable)),
    ],
  }
}
