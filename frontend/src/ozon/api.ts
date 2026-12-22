import { useSession } from '../auth/session'

export const ozon = '/api/unit-economics-1c/ozon'
export const commentsUrl = '/api/unit-economics-1c/product-comments/OZON'

export type Amount = number | string
export interface Identity {
  store_slug: string
  article: string
}
export interface Product extends Identity {
  id: string
  name: string
  store_name: string
  barcode: string | null
  image_url: string | null
  mp_sku: string | null
  mp_product_id: string | null
  stock_paused: boolean
}
export interface Coverage {
  days: number
  expected_days: number
  complete: boolean
  stale: boolean
  missing_dates: string[]
  partial_dates: string[]
}
export interface Economics {
  turnover: number | null
  margin: number | null
  roi: number | null
  turnover_coverage: Coverage | null
}
export type MarginInputs = Record<string, Amount | null>
export interface Current extends Economics {
  day_profit: Amount | null
  day_purchase_value: Amount | null
  expected_buyouts: Amount | null
  daily_complete: boolean
  calculation: { inputs: MarginInputs; missing: string[]; issues: string[] } | null
}
export interface Period extends Economics {
  purchase_value: Amount | null
  roi_purchase_value: Amount | null
  margin_coverage: Coverage | null
  roi_coverage: Coverage | null
}
export interface Advertising {
  drr: number | null
  spend: number | null
  ctr: number | null
  cpc: number | null
  clicks: number | null
  impressions: number | null
  click_spend: Amount | null
  coverage: Coverage | null
  traffic_coverage: Coverage | null
  drr_coverage: Coverage | null
  drr_basis: { turnover: Amount | null; spend: Amount | null; buyout_percent: number | null } | null
}
export interface Stock {
  total: number | null
  fbs: number | null
  fbo: number | null
  fulfillment: number | null
  days: number | null
  average_daily_orders: number | null
  inbound: number | null
  inbound_partial: boolean
  inbound_state: string
  coverage: Coverage | null
  fulfillment_locations: {name: string; quantity: number}[]
}
export interface Metrics extends Product {
  rating: number | null
  reviews_count: number | null
  manager: string | null
  tag: string | null
  tag_data: Record<string, Amount | null>
  is_new: boolean | null
  sales_days: number | null
  current_economics: Current
  economics_7d: Period
  advertising: Advertising
  stock: Stock
  data_issues: {code: string; source: string | null; field: string | null; detail: string | null}[]
  period_issues: string[]
  calculation_incomplete: boolean
}
export interface ReportPublication {
  version: string
  published_at: string
}
export interface DashboardMetrics {
  products: Metrics[]
  period_days: number
  period_from: string
  period_to: string
  period_mode: 'custom' | 'preset'
  last_complete_day: string
  publication?: ReportPublication
}
export interface Store { slug: string; name: string; marketplaces: string[] }
export interface Context { economics_preview: boolean; stores: Store[] }
export interface Comment extends Identity { text: string }
export type PriceField = 'base_price' | 'seller_price' | 'black_price' | 'green_price'
interface CalculatorAdvertisingWeek {
  net_order_units: number | null
  period: {start: string; end: string}
  missing_dates: string[]
  partial_dates: string[]
  unknown_cancelled: number
}
interface CalculatorMetrics {
  click_per_unit: Amount | null
  order_per_unit: Amount | null
  buyout?: {unknown_cancelled: number}
  orders_count: number | null
  turnover: Amount | null
  buyout_percent: number | null
  total_drr: Amount | null
  other_drr: Amount | null
  click_spend: Amount | null
  order_spend: Amount | null
  other_spend: Amount | null
  advertising_week: CalculatorAdvertisingWeek | null
  other_breakdown: object[]
  clicks: {drr: number | null}
  orders: {drr: number | null}
}
export interface FboCostSnapshot {
  period: {start: string; end: string}
  cost_basis: {ordered: number; cancelled: number; buyout_percent: number | null} | null
}
interface LogisticsCohorts {
  completed_expenses: Amount
  completed_units: number
  retained_units: number
  early_expenses: Amount
  early_units: number
  early_cancelled_units: number
  pending_delivery_expenses: Amount
  quantities_known: boolean
}
export interface Detail extends Omit<Metrics, 'period_issues'> {
  price: Record<PriceField, {amount: Amount | null; currency: string | null; stale: boolean; state: string; received_at: string | null}>
  details: {purchase_cost: number | null; fulfillment_cost: number | null; team_commission_percent: number | null; source_sheet_title: string | null; source_row: number | null; source_synced_at: string | null}
  commission: {amount: Amount | null; percent: Amount | null}
  cabinet: {expenses: Record<string, Amount | null>; target_drr_percent: number; target_roi_percent: number} | null
  calculator: CalculatorMetrics | null
  logistics: {snapshot: FboCostSnapshot & {total_expenses: Amount; inputs: MarginInputs; actual_per_unit: Amount | null; modeled_per_unit: Amount | null; cohorts?: LogisticsCohorts | null} | null; stale: boolean}
  storage: {snapshot: FboCostSnapshot & {expenses: Amount; per_unit: Amount | null} | null; stale: boolean; fbs_only_zero?: boolean}
  new_product_costs: {
    logistics: {volume_l: Amount | null} | null
    storage?: {period: {start: string; end: string; day: string}; expenses: Amount; expected_units: Amount} | null
  } | null
}
export interface OperationHistory {
  items: Operation[]
  price_change_in_progress?: boolean
}
export interface Operation {
  id: string
  verification_deadline_at?: string | null
  expires_at?: string
  sent_at?: string | null
  price_sent_at?: string | null
  minimum_verified_at?: string | null
  state: string
  issue?: string | null
  errors?: {code: string; message: string}[]
  price?: {amount: Amount; currency: string}
  plan?: {
    price: Amount; previous_price: Amount; old_price: Amount; min_price: Amount; previous_min_price?: Amount | null; currency: string
    prediction?: Record<PriceField, Amount | null>
    previous_prices?: Record<PriceField, {amount: Amount | null}> | null
    promotions_skipped?: boolean
    impacts: {action_id: number; title: string; expected_participation: boolean | null}[]
  } | null
  current_price?: {amount: Amount} | null
  calculation?: {result: Result} | null
  warnings?: string[]
  reason?: string | null
  updated_at: string
}
export interface Result { margin: Amount | null; roi: Amount | null; day_profit?: Amount | null; daily_profit?: Amount | null }

export class ApiError extends Error {
  readonly status: number
  readonly code: string

  constructor(status: number, code: string, message: string) {
    super(message)
    this.status = status
    this.code = code
  }
}

export async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers)
  headers.set('Accept', 'application/json')
  if (options.body) headers.set('Content-Type', 'application/json')
  const response = await fetch('/static/checkstock-ui' + path, {
    ...options, credentials: 'same-origin', cache: 'no-store', redirect: 'error', headers,
  })
  if (response.status === 401 && !options.signal?.aborted) await useSession.getState().checkSession()
  if (response.ok) {
    const body = await response.json() as T
    const version = response.headers.get('X-Ozon-Report-Version')
    const published_at = response.headers.get('X-Ozon-Report-Published-At')
    if (path.startsWith(ozon + '/metrics?') && version && published_at) {
      return {...body, publication: {version, published_at}}
    }
    return body
  }
  const body: {detail?: unknown; error?: unknown} = await response.json().catch(() => ({}))
  const code = typeof body.detail === 'string' ? body.detail : ''
  const message = {
    401: 'Требуется вход в систему.',
    403: 'Нет доступа к запрошенным данным.',
    404: 'Данные не найдены.',
    409: 'Данные изменились. Получите актуальные значения и повторите действие.',
    422: 'Проверьте введённые данные.',
  }[response.status] ?? 'Не удалось выполнить запрос. Повторите попытку.'
  throw new ApiError(response.status, code, code === 'ozon_product_no_stock'
    ? 'Работа с товаром приостановлена до появления остатка.' : message)
}

export function write<T>(path: string, body?: object, method = 'POST') {
  return request<T>(path, {method, body: body === undefined ? undefined : JSON.stringify(body)})
}

export function url(path: string, values: Record<string, string | number>) {
  const query = new URLSearchParams()
  Object.entries(values).forEach(([key, value]) => query.set(key, String(value)))
  return path + '?' + query.toString()
}

export function productKey(product: Identity) {
  return JSON.stringify([product.store_slug, product.article])
}

export function productUrl(path: string, product: Identity, params: Record<string, string | number> = {}) {
  return url(path, {...params, store: product.store_slug, article: product.article})
}
