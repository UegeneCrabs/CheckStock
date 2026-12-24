import type { Cell } from '../unit-economics/format'
import type { Amount, Coverage, Metrics, Product } from './api'
import { coverageText, format, reason } from './format'

export interface Column {
  id: number
  label: string
  width: number
  suffix?: string
  read?: (product: Metrics) => Cell
}

function covered(value: Amount | null, coverage: Coverage | null, notes = ''): Cell {
  return {value, partial: value != null && Boolean(coverage && !coverage.complete), title: [coverageText(coverage), notes].filter(Boolean).join('\n')}
}
function sum(values: (Amount | null | undefined)[]) {
  const known = values.filter((value) => value != null)
  return known.length ? known.reduce<number>((total, value) => total + Number(value), 0) : null
}
function divide(top: number | null, bottom: number | null, factor = 1) {
  return top != null && bottom != null && bottom > 0 ? top / bottom * factor : null
}
const periodNotes = (p: Metrics) => p.period_issues.map(reason).join('\n')
const currentNotes = (p: Metrics) => {
  const calculation = p.current_economics.calculation
  return calculation ? [
    ...calculation.missing.map((code) => 'Нет данных — ' + reason(code)),
    ...calculation.issues.map(reason),
    ...Object.entries(calculation.inputs).map(([field, value]) => reason(field) + ' · ' + format(value, ' ₽')),
  ].join('\n') : ''
}
const tagColumn = (id: number, label: string, width: number, field: string): Column =>
  ({id, label, width, read: (p) => ({value: p.tag_data[field] ?? null})})

export const groups: {key: string; label: string; columns: Column[]}[] = [
  {key: 'product', label: 'Товар', columns: [{id: 0, label: 'Товар', width: 194}]},
  {key: 'newness', label: 'Новинка', columns: [
    {id: 23, label: 'Новинка', width: 78, read: (p) => ({
      value: p.is_new == null ? null : p.is_new ? 'Новинка' : 'Обычный',
      title: p.sales_days == null ? 'Возраст продаж неизвестен' : 'Дней продаж — ' + p.sales_days,
    })},
  ]},
  {key: 'comments', label: 'Комментарии', columns: [{id: 1, label: 'Комментарии', width: 118}]},
  {key: 'actual', label: 'Экономика', columns: [
    {id: 4, label: 'ТО, ₽', width: 102, read: (p) => covered(p.economics_7d.turnover, p.economics_7d.turnover_coverage)},
    {id: 5, label: 'Маржа, ₽', width: 86, read: (p) => covered(p.economics_7d.margin, p.economics_7d.margin_coverage, periodNotes(p))},
    {id: 6, label: 'ROI, %', width: 68, suffix: '%', read: (p) => covered(p.economics_7d.roi, p.economics_7d.roi_coverage, periodNotes(p))},
  ]},
  {key: 'tag', label: 'Тег', columns: [
    tagColumn(11, 'Цель неделя', 66, 'goal_week'), tagColumn(12, 'Цель день', 58, 'goal_day'),
    tagColumn(13, 'Статус стока', 66, 'status'), tagColumn(14, 'Сток закончится', 79, 'ends'),
    tagColumn(15, 'Код товара', 56, 'code'), tagColumn(16, 'Факт прош. недели', 75, 'fact'), tagColumn(17, 'План прош. недели', 75, 'plan'),
  ]},
  {key: 'advertising', label: 'Реклама', columns: [
    {id: 7, label: 'ДРР с выкупом, %', width: 90, suffix: '%', read: (p) => covered(p.advertising.drr, p.advertising.drr_coverage,
      'ТО после отмен · ' + format(p.advertising.drr_basis?.turnover, ' ₽') + '\nРасходы · ' + format(p.advertising.drr_basis?.spend, ' ₽') + '\nВыкуп · ' + format(p.advertising.drr_basis?.buyout_percent, '%'))},
    {id: 8, label: 'Затраты, ₽', width: 100, read: (p) => covered(p.advertising.spend, p.advertising.coverage)},
    {id: 9, label: 'CTR, %', width: 78, suffix: '%', read: (p) => covered(p.advertising.ctr, p.advertising.traffic_coverage)},
    {id: 10, label: 'CPC, ₽', width: 78, read: (p) => covered(p.advertising.cpc, p.advertising.traffic_coverage)},
  ]},
  {key: 'current', label: 'Текущая экономика', columns: [
    {id: 26, label: 'ТО, ₽', width: 88, read: (p) => covered(p.current_economics.turnover, p.current_economics.turnover_coverage)},
    {id: 2, label: 'Маржа на шт., ₽', width: 90, read: (p) => ({value: p.current_economics.margin, title: currentNotes(p)})},
    {id: 3, label: 'ROI, %', width: 70, suffix: '%', read: (p) => ({value: p.current_economics.roi, title: currentNotes(p)})},
  ]},
  {key: 'stock', label: 'Остатки', columns: [
    {id: 18, label: 'Всего', width: 75, read: (p) => ({value: p.stock.total})},
    {id: 19, label: 'FBS', width: 65, read: (p) => ({value: p.stock.fbs})},
    {id: 20, label: 'FBO', width: 65, read: (p) => ({value: p.stock.fbo})},
    {id: 21, label: 'ФФ', width: 65, read: (p) => ({value: p.stock.fulfillment, title: p.stock.fulfillment_locations.map((location) => location.name + ' · ' + location.quantity).join('\n')})},
    {id: 22, label: 'Хватит, дней', width: 90, read: (p) => covered(p.stock.days, p.stock.coverage)},
    {id: 25, label: 'В пути на склады FBO', width: 125, read: (p) => ({
      value: p.stock.inbound, prefix: p.stock.inbound_partial && p.stock.inbound != null ? '≥ ' : '',
      partial: p.stock.inbound_partial, title: p.stock.inbound_partial ? reason('inbound_missing') : '',
    })},
  ]},
]
export const columns = groups.flatMap((group) => group.columns)

export interface Row {
  product: Product
  metrics?: Metrics
  comment: string
}

export function matchingRows(rows: Row[], query: string, store: string, status: string) {
  const search = query.trim().toLocaleLowerCase('ru')
  return rows.filter((row) => {
    const {product, metrics, comment} = row
    if (store !== 'all' && product.store_slug !== store) return false
    if (status === 'incomplete' && metrics?.calculation_incomplete !== true) return false
    if (status === 'new' && metrics?.is_new !== true) return false
    if (status === 'negative' && !(Number(metrics?.economics_7d.margin) < 0)) return false
    if (search && ![
      product.name, product.article, product.barcode, product.mp_sku, product.store_name, metrics?.manager, metrics?.tag, comment,
      ...columns.map((column) => metrics ? column.read?.(metrics).value : null),
    ].some((value) => String(value ?? '').toLocaleLowerCase('ru').includes(search))) return false
    return true
  })
}

export type Filters = Record<string, ReadonlySet<string> | null>

function columnValue(row: Row, id: number) {
  if (id === 0) return row.product.name
  if (id === 1) return row.comment
  return String((row.metrics && columns.find(column => column.id === id)?.read?.(row.metrics).value) ?? '')
}

function filteredRows(rows: Row[], filters: Filters, except?: number) {
  const active = Object.entries(filters).flatMap(([key, selection]) =>
    selection && Number(key) !== except ? [{id: Number(key), selection}] : [])
  return rows.filter(row => active.every(({id, selection}) => selection.has(columnValue(row, id))))
}

const collator = new Intl.Collator('ru', {numeric: true})

function compareValues(a: string, b: string, id: number, direction: number) {
  if (!a || !b) return Number(!a) - Number(!b)
  const numeric = ![0, 1, 13, 14, 15, 23].includes(id)
  const order = numeric && Number.isFinite(Number(a)) && Number.isFinite(Number(b))
    ? Number(a) - Number(b) : collator.compare(a, b)
  return direction * order
}

export function filterValues(rows: Row[], filters: Filters, id: number) {
  const values = filteredRows(rows, filters, id).map(row => columnValue(row, id))
  return [...new Set(values)].sort((a, b) => compareValues(a, b, id, 1))
}

export function tableRows(rows: Row[], filters: Filters, sort: number, direction: number) {
  const result = filteredRows(rows, filters)
  if (sort < 0) return result
  return result.sort((a, b) => compareValues(columnValue(a, sort), columnValue(b, sort), sort, direction))
}

export function totals(rows: Row[]) {
  const products = rows.flatMap((row) => row.metrics ? [row.metrics] : [])
  const current = products.map((p) => p.current_economics).filter((p) => p.day_profit != null)
  const period = products.map((p) => p.economics_7d).filter((p) => p.margin != null)
  const drr = products.map((p) => p.advertising.drr_basis).filter((basis) =>
    basis && basis.spend != null && basis.turnover != null && (Number(basis.turnover) === 0 || basis.buyout_percent != null))
  const traffic = products.map((p) => p.advertising).filter((p) => p.clicks != null && p.impressions != null && p.spend != null)
  const stock = products.map((p) => p.stock).filter((p) => p.total != null && p.average_daily_orders != null)
  const given: Record<number, number | null> = {
    2: divide(sum(current.map((p) => p.day_profit)), sum(current.map((p) => p.expected_buyouts))),
    3: current.some((p) => p.day_purchase_value == null) ? null : divide(sum(current.map((p) => p.day_profit)), sum(current.map((p) => p.day_purchase_value)), 100),
    6: period.some((p) => p.roi_purchase_value == null) ? null : divide(sum(period.map((p) => p.margin)), sum(period.map((p) => p.roi_purchase_value)), 100),
    7: divide(sum(drr.map((p) => p?.spend)), sum(drr.map((p) => Number(p?.turnover) * Number(p?.buyout_percent) / 100)), 100),
    9: divide(sum(traffic.map((p) => p.clicks)), sum(traffic.map((p) => p.impressions)), 100),
    10: divide(sum(traffic.map((p) => p.spend)), sum(traffic.map((p) => p.clicks))),
    22: divide(sum(stock.map((p) => p.total)), sum(stock.map((p) => p.average_daily_orders))),
  }
  return Object.fromEntries(columns.filter((column) => column.read).map((column) => {
    const cells = products.map((product) => column.read?.(product))
    const value = column.id in given ? given[column.id] : [23, 13, 14, 15].includes(column.id)
      ? null : sum(cells.map((cell) => cell?.value))
    const partial = cells.length !== rows.length || cells.some((cell) => cell?.partial || cell?.value == null)
    return [column.id, {value, partial, prefix: column.id === 25 && partial && value != null ? '≥ ' : ''}]
  })) as Record<number, Cell>
}
