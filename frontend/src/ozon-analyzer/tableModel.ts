import '../../../static/analytics/analyzer-model.js'
import type { AnalyzerData, AnalyzerRow } from './api'

export type Group = 'product' | 'team' | 'base' | 'traffic' | 'performance' | 'goals' | 'week' | 'plan' | 'turnover' | 'notes'
export type Cell = string | number | null
export type ColumnType =
  'number' | 'percent' | 'roi' | 'drr' | 'decimal' | 'money' | 'difference' | 'deviation' |
  'day' | 'note' | 'stock' | 'rating' | 'product' | 'name' | 'photo' | 'text' | 'person' | 'project' |
  'code' | 'goal' | 'spacer'
export type Tone = 'all' | 'red' | 'green' | 'neutral' | 'empty'
export type Segment = 'all' | 'negative' | 'new'
export type TurnoverKey = 'plan' | 'fact' | 'forecast' | 'deviation' | 'difference'

export interface Column {
  key: string
  group: Group
  type: ColumnType
  label: string
  index: number
  width: number
  idx?: number
  metric?: 'carts' | 'ctr' | 'impressions'
  frozenLeft?: number
  wbOnly?: boolean
}

export interface TableQuery {
  query: string
  segment: Segment
  color: Tone
  colorColumn: number
  filters: Record<number, Set<string>>
  sort: number
  direction: 1 | -1
}

interface Quality {
  partial: boolean
  stale: boolean
  reasons: string[]
}

interface Turnover extends Record<TurnoverKey, number | null> {
  partial: Record<TurnoverKey, boolean>
  stale: Record<TurnoverKey, boolean>
}

interface AnalyzerModel {
  fields: Column[]
  groups: Record<Group, string>
  columnId: (column: Column) => string
  value: (row: AnalyzerRow, column: Column) => Cell
  numeric: (column: Column) => boolean
  filter: (rows: AnalyzerRow[], state: TableQuery) => AnalyzerRow[]
  filterValue: (row: AnalyzerRow, column: Column) => string
  tableRows: (rows: AnalyzerRow[], state: TableQuery) => AnalyzerRow[]
  displayColumns: (groups: Set<Group>, separate: boolean, width: number, hidden: Set<string>) => Column[]
  summaryDetails: (rows: AnalyzerRow[], column: Column) => Quality & { value: number | null }
  metricQuality: (row: AnalyzerRow, field: string) => Quality
  qualityHelp: (quality: Quality) => string
  qualityLabel: (quality: Quality) => string
  metricHelp: (row: AnalyzerRow, field: string, config: { marketplace: string }, unknown: boolean) => string
  turnoverTotals: (rows: AnalyzerRow[]) => Turnover
  storeTurnover: (rows: AnalyzerRow[]) => (Turnover & { store: string; project: string })[]
  orderProgress: (orders: number, goal: number | null) => { state: 'under' | 'over' | 'met'; split: number; difference: number } | null
  qualityCsv: (
    rows: AnalyzerRow[], columns: Column[], value: (row: AnalyzerRow, column: Column) => Cell,
    label: (column: Column) => string, field: undefined, enabled: boolean,
  ) => Cell[][]
  csvCell: (value: Cell) => string
  cartInterval: (day: string) => string
}

export const metrics = (globalThis as typeof globalThis & { CheckStockAnalyzer: AnalyzerModel }).CheckStockAnalyzer
export const fields = metrics.fields.filter(column => !column.wbOnly && column.type !== 'spacer')
export const groups = Object.entries(metrics.groups) as [Group, string][]
export const days = ['Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Вс']
export const minWeek = '2000-01-03'

const moscowDay = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Europe/Moscow' })
const shortDay = new Intl.DateTimeFormat('ru-RU', { timeZone: 'UTC', day: '2-digit', month: '2-digit' })

export function currentMoscowDay() {
  return moscowDay.format(new Date())
}

export function shiftDay(day: string, offset: number) {
  const date = new Date(day + 'T12:00:00Z')
  date.setUTCDate(date.getUTCDate() + offset)
  return date.toISOString().slice(0, 10)
}

export function monday(day: string) {
  return shiftDay(day, -((new Date(day + 'T12:00:00Z').getUTCDay() + 6) % 7))
}

export function shortDate(day: string) {
  return shortDay.format(new Date(day + 'T12:00:00Z'))
}

export function weekLabel(start: string) {
  const end = shiftDay(start, 6)
  return shortDate(start) + '–' + shortDate(end) + ' ' + end.slice(0, 4)
}

export function number(value: number | null, digits = 0) {
  return value == null ? '—' : value.toLocaleString('ru-RU', { maximumFractionDigits: digits })
}

export function columnLabel(column: Column, data?: AnalyzerData) {
  if (column.key === 'wallet') return 'Цена с Ozon Картой'
  if (column.key === 'price') return 'Цена продавца'
  if (!data) return column.label.replaceAll('<br>', ' ')
  const index = column.idx ?? 0
  if (column.type === 'day' || column.type === 'note') return days[index] + ' ' + shortDate(data.week[index])
  if (column.metric) {
    const label = column.metric === 'carts' ? 'Корзины · 03:00–03:00 МСК' : column.label
    return data.traffic_days[index] ? label + ' ' + shortDate(data.traffic_days[index]) : label
  }
  return column.label.replace('вчера', shortDate(shiftDay(data.anchor, -1))).replaceAll('<br>', ' ')
}

export function columnHelp(column: Column, data: AnalyzerData) {
  if (column.type === 'day') return 'Заказы Ozon FBO + FBS за ' + columnLabel(column, data)
  if (column.metric === 'carts' && data.traffic_days[column.idx ?? 0]) {
    return metrics.cartInterval(data.traffic_days[column.idx ?? 0]) + '. Добавления в корзину по сохранённому отчёту Ozon.'
  }
  if (column.key === 'drr' || column.key === 'yesterdayDrr') return 'Реклама / (валовая сумма заказов × датированный выкуп) × 100%. Только совпадающие известные даты.'
  if (column.key === 'stock') return 'Последний сохранённый остаток FBO + FBS. Если часть источников отсутствует, показана известная часть.'
  if (column.key === 'fact') return 'Валовая сумма заказов за сегодня по полному артикулу продавца.'
  if (column.key === 'forecast') return 'Собственный коэффициент D магазина × валовый ТО за сегодня.'
  return columnLabel(column, data)
}

export function formatCell(value: number | null, type: ColumnType) {
  if (value == null) return '—'
  const sign = value > 0 && (type === 'deviation' || type === 'difference') ? '+' : ''
  if (type === 'percent' || type === 'drr' || type === 'roi' || type === 'deviation') {
    return sign + number(value, 2) + '%'
  }
  if (type === 'difference' || type === 'money') return sign + number(value, 2) + ' ₽'
  return number(value, type === 'decimal' || type === 'rating' ? 2 : 0)
}

export function downloadRows(rows: AnalyzerRow[], data: AnalyzerData) {
  const content = metrics.qualityCsv(
    rows, fields,
    (row, column) => column.type === 'photo' ? row.image : metrics.value(row, column),
    column => columnLabel(column, data), undefined, true,
  )
  const csv = '\uFEFF' + content.map(line => line.map(metrics.csvCell).join(';')).join('\r\n')
  const target = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }))
  const link = document.createElement('a')
  link.href = target
  link.download = 'ozon-analyzer-' + data.week[0] + '.csv'
  link.click()
  setTimeout(() => URL.revokeObjectURL(target), 1000)
}
