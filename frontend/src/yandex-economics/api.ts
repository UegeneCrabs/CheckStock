import { useEffect, useState } from 'react'
import { useSession } from '../auth/session'
import { fetchApi, reactDataUrl } from '../browser-api'

export const base = '/api/v2/sales/unit-economics-1c/yandex-market'
const marketplaceBase = '/api/v2/marketplaces/yandex-market'
export const catalogPath = marketplaceBase + '/products'
export const commentsPath = '/api/unit-economics-1c/product-comments/YANDEX%20MARKET'
export type Amount = number | string | null
export type Identity = { store_slug: string; article: string }
export type ProductComment = Identity & { text: string }
export type Coverage = { complete: boolean; days?: number; expected_days?: number; reasons?: string[] }
export type Store = { slug: string; name: string; marketplaces: string[] }
export type Prices = {
  seller_price?: Amount; buyer_price?: Amount; pay_price?: Amount
  spp_percent?: Amount; pay_discount_percent?: Amount
  seller_fresh?: boolean; buyer_estimated?: boolean; pay_estimated?: boolean; status?: string | null
}
export type Catalog = Identity & {
  product_key: string
  name?: string | null; store_name?: string; barcode?: string | null; image_url?: string | null
  mp_product_id?: string | null; mp_sku?: string | null
  rating?: Amount; reviews_count?: number | null; is_new?: boolean | null
  tag_data?: { goal_week?: Amount; goal_day?: Amount; status?: string | null; ends?: Amount; code?: string | null; fact?: Amount; plan?: Amount }
}
export type Stock = Identity & {
  name?: string | null; barcode?: string | null
  fbs?: number | null; fbo?: number | null; fulfillment?: number | null; total?: number | null; sellable?: number | null
  inbound?: number | null; inbound_partial?: boolean; inbound_message?: string | null
}
type Economics = { margin?: Amount; roi?: Amount; turnover?: Amount; complete?: boolean; messages?: string[] }
export type Current = Economics & {
  day_profit?: Amount; day_purchase_value?: Amount; expected_buyouts?: Amount; daily_complete?: boolean
  orders?: Amount; buyout_percent?: Amount; advertising_spend?: Amount; purchase_value?: Amount
  issues?: { margin: string[]; roi: string[] }
}
export type PeriodCoverage = {
  complete: boolean; days: number; expected_days: number
  missing_parameters: Record<string, string[]>; unavailable_dates: string[]
}
type PeriodTotals = {
  margin?: Amount; roi?: Amount; turnover?: Amount; turnover_coverage?: Coverage | null
  purchase_value?: Amount; roi_purchase_value?: Amount
}
type Actual = PeriodTotals & { coverage?: PeriodCoverage }
type AddressedActual = PeriodTotals & {
  complete?: boolean; messages?: string[]
  margin_coverage?: Coverage | null; roi_coverage?: Coverage | null
}
export type Advertising = {
  drr?: Amount; spend?: Amount; ctr?: Amount; cpc?: Amount; delivered?: Amount; clicks?: Amount; impressions?: Amount
  per_delivery?: Amount
  sales_spend?: Amount; sales_revenue?: Amount; sales_drr?: Amount
  impression_spend?: Amount; impressions_order_basis?: Amount; impressions_drr?: Amount
  coverage?: Coverage | null; drr_coverage?: Coverage | null
}
export const valueLabels = {
  seller_price: ['Цена без СПП', '₽'], buyer_price: ['Цена с СПП', '₽'], pay_price: ['Цена с картой Пэй', '₽'],
  plan_drr: ['ДРР с выкупом', '%'], buyout_percent: ['Процент выкупа', '%'],
  advertising_per_buyout: ['Реклама на один выкуп', '₽'], purchase_price: ['Закупочная стоимость', '₽'],
  fulfillment_cost: ['Затраты на ФФ', '₽'], commission_percent: ['Комиссия ЯМ', '%'],
  payment_acceptance: ['Приём платежа (Эквайринг 2)', '₽'], acquiring_percent: ['Перевод платежа (Эквайринг 1)', '%'],
  vat_percent: ['НДС', '%'], usn_percent: ['УСН', '%'], logistics_total: ['Логистика на один выкуп', '₽'],
  delivery_customer: ['Доставка покупателю', '₽'], middle_mile: ['Средняя миля', '₽'], delivery_other: ['Прочая доставка', '₽'],
  logistics_returns: ['Возвраты', '₽'], transit_cost: ['Транзит', '₽'], volume_l: ['Объём', 'л'],
  length: ['Длина', 'см'], width: ['Ширина', 'см'], height: ['Высота', 'см'], weight: ['Вес', 'кг'],
  company_commission_percent: ['Комиссия компании', '%'], loss_percent: ['Потери', '%'], disposal_cost: ['Утилизация', '₽'],
} as const
type Values = Partial<Record<keyof typeof valueLabels, Amount>> & { category_name?: string | null }
type Result = { margin?: Amount; margin_percent?: Amount; roi?: Amount; messages?: string[]; costs?: Record<string, Amount> }
export type HistoryDay = {
  day: string; orders_count?: number | null; net_orders_count?: number | null; expected_buyouts?: Amount
  advertising_spend?: Amount; profit?: Amount; complete?: boolean; messages?: string[]
}
export type Detail = {
  scheme?: 'FBY' | 'FBS'; values?: Values; result?: Result; calculator_values?: Values
  calculator_result?: Result; history?: HistoryDay[]
}
export type Calculation = Identity & {
  price?: { current?: Amount; with_spp?: Amount; with_wallet?: Amount }
  price_check?: Prices
  current_economics?: Current; economics_7d?: Actual; advertising?: Advertising
  stock?: { days?: Amount; orders_21d?: Amount; average_daily_orders?: Amount; coverage?: Coverage | null }
  data_errors?: string[]
}
export type AddressedCalculation = Omit<Calculation, 'economics_7d'> & {
  economics_7d?: AddressedActual
  ym_economics?: Detail | null
}
export type Period = {
  period_days: number; period_from: string; period_to: string; period_mode: 'preset' | 'custom'; last_complete_day?: string
}
export type Calculations<T extends Identity = Calculation> = Period & { calculations: T[] }
export type Turnover = { store_slug: string; product_key: string; turnover: Amount; turnover_coverage: Coverage | null }
export type Turnovers = Period & { turnovers: Turnover[] }

export function productKey(product: Identity) {
  return JSON.stringify([product.store_slug, product.article])
}

export class ApiError extends Error {
  readonly status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function request<T>(path: string, options: RequestInit): Promise<T> {
  const response = await fetchApi(reactDataUrl(path), options)
  if (response.status === 401 && !options.signal?.aborted) await useSession.getState().checkSession()
  if (!response.ok) {
    const body = await response.json().catch(() => null) as { error?: unknown } | null
    const message = response.status === 403 ? 'Нет доступа к запрошенным данным.'
      : typeof body?.error === 'string' ? body.error : 'Не удалось выполнить запрос.'
    throw new ApiError(response.status, message)
  }
  return response.json() as Promise<T>
}

export function writeComment(comment: ProductComment, signal: AbortSignal) {
  return request<ProductComment>(commentsPath, { signal, method: 'PUT', body: JSON.stringify(comment) })
}

type State<T> = { status: 'loading' } | { status: 'ready'; data: T } | { status: 'error'; error: unknown }

export function useYandexResource<T>(path: string | null) {
  const [attempt, setAttempt] = useState(0)
  const [result, setResult] = useState<{ path: string; attempt: number; state: State<T> }>()
  useEffect(() => {
    if (path === null) return
    const controller = new AbortController()
    queueMicrotask(() => {
      if (controller.signal.aborted) return
      void request<T>(path, { signal: controller.signal }).then(
        data => {
          if (!controller.signal.aborted) setResult({ path, attempt, state: { status: 'ready', data } })
        },
        error => {
          if (!controller.signal.aborted) setResult({ path, attempt, state: { status: 'error', error } })
        },
      )
    })
    return () => controller.abort()
  }, [path, attempt])
  const state: State<T> = result?.path === path && result.attempt === attempt ? result.state : { status: 'loading' }
  return { state, retry: () => setAttempt(value => value + 1) }
}

export function calculationPath(period: string, product?: Identity) {
  const query = new URLSearchParams(period)
  if (product) {
    query.set('store', product.store_slug)
    query.set('article', product.article)
  }
  return base + '/calculations?' + query
}

export function turnoverPath(period: string) {
  const query = new URLSearchParams(period)
  query.set('scope', 'unit_economics')
  return marketplaceBase + '/turnover?' + query
}
