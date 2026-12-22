import type { Amount, Coverage } from './api'

const number = new Intl.NumberFormat('ru-RU', {maximumFractionDigits: 2})
const dateTime = new Intl.DateTimeFormat('ru-RU', {dateStyle: 'short', timeStyle: 'short', timeZone: 'Europe/Moscow'})

export function format(value: Amount | null | undefined, suffix = '') {
  if (value == null) return '—'
  return (value !== '' && Number.isFinite(Number(value)) ? number.format(Number(value)) : String(value)) + suffix
}

export function formatTime(value: string | null) {
  return value ? dateTime.format(new Date(value)) + ' МСК' : 'Время не сохранено'
}

export function coverageText(coverage: Coverage | null | undefined) {
  if (!coverage) return ''
  return [
    'Учтено ' + coverage.days + ' из ' + coverage.expected_days + ' дней.',
    coverage.missing_dates.length ? 'Нет данных за ' + coverage.missing_dates.join(', ') : '',
    coverage.partial_dates.length ? 'Неполные данные за ' + coverage.partial_dates.join(', ') : '',
    coverage.stale ? 'Часть данных устарела.' : '',
  ].filter(Boolean).join('\n')
}

const reasons: Record<string, string> = {
  stock_missing: 'Не загружены остатки товара Ozon',
  stock_partial: 'Остатки Ozon FBS/FBO загружены не полностью',
  reputation_missing: 'Оценки и отзывы Ozon ещё не загружены',
  source_missing: 'Товар не найден в листах OZON таблицы 1С',
  inbound_missing: 'Нет полного свежего снимка поставок Ozon',
  turnover_unavailable: 'Нет полной выгрузки оборота за выбранный период',
  orders_unavailable: 'Нет полной выгрузки заказов за выбранный период',
  advertising_unavailable: 'Нет выгрузки Performance API за выбранный период',
  snapshot: 'Нет дневного снимка параметров',
  orders_count: 'Количество заказов',
  advertising_spend: 'Расходы на рекламу',
  orders_partial: 'Выгрузка заказов устарела',
  advertising_partial: 'Реклама загружена не полностью или устарела',
  sources_stale: 'Часть параметров из предыдущей выгрузки',
  logistics_partial: 'Начисления логистики неполные',
  logistics_estimated: 'Тарифная оценка логистики',
  storage_estimated: 'Хранение по средней стоимости в магазине',
  storage_partial: 'Данные хранения неполные',
  buyout_default: 'Применён выкуп по умолчанию',
  buyout_partial: 'Выкуп рассчитан по подтверждённым исходам, часть отмен исключена',
}
export const marginLabels: Record<string, string> = {
  seller_price: 'Цена с учётом акции', purchase: 'Закупка', fulfillment: 'ФФ',
  commission_amount: 'Комиссия Ozon FBO', logistics_amount: 'Логистика', storage_amount: 'Хранение',
  advertising_amount: 'Реклама на ожидаемый выкуп', acquiring_amount: 'Эквайринг',
  team_amount: 'Комиссия компании', unallocated_amount: 'Прочее нераспределённое',
  vat_amount: 'НДС', usn_amount: 'УСН', buyout_percent: 'Выкуп',
}
export function reason(code: string) {
  return reasons[code] ?? marginLabels[code] ?? code
}

export function readPreference<T>(key: string, fallback: T): T {
  try { return JSON.parse(localStorage.getItem(key) ?? 'null') as T ?? fallback }
  catch { return fallback }
}

export function savePreference(key: string, value: unknown) {
  try { localStorage.setItem(key, JSON.stringify(value)) } catch { return }
}
