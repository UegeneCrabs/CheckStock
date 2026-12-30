import { useDailyHistory } from '../unit-economics/useDailyHistory'
import type { HistoryDay, Period } from './api'
import { numeric } from './products'

export function useProductHistory(days: HistoryDay[], period?: Period) {
  return useDailyHistory(days.map(item => ({
    day: item.day, orders: item.net_orders_count ?? item.orders_count ?? null, units: numeric(item.expected_buyouts),
    ads: numeric(item.advertising_spend), margin: numeric(item.profit), complete: item.complete, messages: item.messages,
  })), {units: 'Выкупы, расчёт', period})
}
