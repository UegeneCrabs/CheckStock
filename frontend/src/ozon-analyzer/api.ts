import { request, url, write } from '../ozon/api'

const base = '/api/analytics/ozon'

export interface AnalyzerStore {
  slug: string
  name: string
}

export interface AnalyzerNote {
  id: number
  store_slug: string
  article: string
  action_date: string
  note: string
  user_id: number | null
  user_name: string
  created_at: string
  can_edit: boolean
  updated_at: string | null
  updated_by: string | null
}

export interface AnalyzerIssue {
  field: string
  reason: string
  day?: string | null
  observed_at?: string | null
  next_retry_at?: string | null
}

export interface AnalyzerQuality {
  complete: boolean
  stale: boolean
  reasons: string[]
  expected_dates: string[]
  known_dates: string[]
}

export interface AnalyzerRow {
  id: string
  metricIdentity: 'fullArticle'
  store_slug: string
  marketplace: 'OZON'
  metric_key: string
  project: string
  article: string
  barcode: string
  barcodes: string[]
  name: string
  image: string
  manager: string
  category: string
  code: string
  is_new: boolean | null
  stock: number | null
  stockPartial: boolean
  stockDays: number | null
  stockDailyOrders: number | null
  stockOrdersComplete: boolean
  stockStatus: string | null
  stockEnds: string | number | null
  roi: number | null
  currentRoi: number | null
  drr: number | null
  previousPrice: number | null
  impressions: (number | null)[]
  clicks: (number | null)[]
  ctr: (number | null)[]
  carts: (number | null)[]
  spend: number | null
  yesterdayDrr: number | null
  totalCtr: number | null
  rating: number | null
  week: (number | null)[]
  goal: number | null
  dayGoal: number | null
  spp: number | null
  wallet: number | null
  price: number | null
  coeff: number | null
  plan: number | null
  fact: number | null
  forecast: number | null
  difference: number | null
  deviation: number | null
  notes: AnalyzerNote[][]
  noteHistory: AnalyzerNote[]
  updated: Record<string, string | null>
  coverage: {
    orders?: number
    expected?: number
    advertising?: number
    roiComplete?: boolean
    roiMessages?: string[]
    [field: string]: unknown
  }
  weights: Record<string, number | null>
  field_issues: AnalyzerIssue[]
  quality: Record<string, AnalyzerQuality>
  carts_source_days: string[]
  carts_provisional: boolean[]
}

export interface AnalyzerData {
  ok: boolean
  rows: AnalyzerRow[]
  week: string[]
  traffic_days: string[]
  today: string
  anchor: string
  period_from: string
  period_to: string
  previous_from: string
  previous_to: string
  stockPreviousFrom: string
  stockPreviousTo: string
  turnover_day: string
  coefficient_hour: number
  coefficient_valid_until: string
  loaded_at: string
}

export interface ForecastSettingsData {
  revision: number
  hourly_d_coefficients: { hour: number; value: number | null }[]
}

export async function getAnalyzer(week: string, signal: AbortSignal) {
  const data = await request<AnalyzerData>(url(base + '/analyzer', { week }), { signal })
  if (!data.ok) throw new Error('Не удалось загрузить данные.')
  return data
}

export async function getAnalyzerStores(signal: AbortSignal) {
  const context = await request<{ stores: (AnalyzerStore & { marketplaces: string[] })[] }>('/api/ui/context', { signal })
  return context.stores.filter(store => store.marketplaces.includes('OZON'))
}

export async function createNote(input: { store: string; article: string; day: string; note: string }) {
  const response = await write<{ ok: boolean; note: AnalyzerNote }>(base + '/analyzer/notes', input)
  return response.note
}

export async function updateNote(id: number, input: { note: string; previous_note: string }) {
  const response = await write<{ ok: boolean; note: AnalyzerNote }>(base + '/analyzer/notes/' + id, input, 'PUT')
  return response.note
}

function forecastPath(store: string) {
  return base + '/settings/' + encodeURIComponent(store)
}

export function getForecast(store: string, signal?: AbortSignal) {
  return request<ForecastSettingsData>(forecastPath(store), { signal })
}

export function saveForecast(store: string, input: ForecastSettingsData) {
  return write<ForecastSettingsData>(forecastPath(store), input, 'PUT')
}
