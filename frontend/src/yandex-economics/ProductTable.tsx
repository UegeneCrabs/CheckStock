import { useState } from 'react'
import { useColumnSizing } from '../unit-economics/columnSettings'
import type { CommentState, TableColumn, TableProps as SharedProps } from '../unit-economics/tableModel'
import type { Period } from './api'
import { columnValue, compareValues, type VisibleGroup, type Filters, type Sort } from './columns'
import { format, totals } from './products'
import type { Product } from './products'

type Ready = { turnover: boolean; calculations: boolean; catalog: boolean; stock: boolean; context: boolean; comments: boolean }

export function columnReady(ready: Ready, id: string) {
  if (!ready.turnover) return false
  const [key, index] = id.split(':')
  if (key === 'comments') return ready.comments
  if (key === 'actual' && index === '0') return true
  if (key === 'product' || key === 'newness' || key === 'tag') return ready.catalog
  if (key === 'stock' && index !== '4') return ready.stock
  return ready.calculations
}

export type ListingProps = {
  preferenceKey?: string
  scale: number
  tableScale: number
  groups: VisibleGroup[]
  sort: Sort
  onSort: (sort: Sort) => void
  filters: Filters
  onFilter: (id: string, value: ReadonlySet<string> | null) => void
  ready: Ready
  loadingRows: boolean
  rows: Product[]
  comments: { text: (key: string) => string; field: (row: Product) => CommentState }
  selected: Product | null
  period?: Period
  onOpen: (product: Product, trigger: HTMLButtonElement) => void
}

const kinds: Record<string, TableColumn['kind']> = {
  'product:0': 'product', 'comments:0': 'comment', 'newness:0': 'newness',
  'current:1': 'roi', 'actual:2': 'roi', 'advertising:0': 'drr',
  'stock:1': 'fbs', 'stock:2': 'fbo', 'stock:3': 'warehouse',
  'tag:2': 'status', 'tag:3': 'text', 'tag:4': 'code',
}

export function useProductTable({
  preferenceKey, scale, tableScale, groups, filters, onFilter, sort, onSort, ready, loadingRows, rows: source,
  selected, onOpen, period, comments,
}: ListingProps): SharedProps<Product> {
  const [page, setPage] = useState(1)
  const [size, setSize] = useState(20)
  const sizing = useColumnSizing(scale, preferenceKey)
  const selections = Object.entries(filters)
  const value = (row: Product, id: string) => id === 'comments:0' ? comments.text(row.key) : columnValue(row, id)
  const matches = (row: Product, except?: string) => selections.every(([id, selected]) =>
    id === except || !selected || selected.has(value(row, id)))
  const rows = source.filter(row => matches(row))
  if (sort && columnReady(ready, sort.id)) {
    const [key, index] = sort.id.split(':')
    const group = groups.find(group => group.key === key)
    const numeric = !!group && group.columns.length > 1 && !group.columns[Number(index)].text
    rows.sort((a, b) => compareValues(value(a, sort.id), value(b, sort.id), numeric, sort.direction))
  }

  const summary = totals(rows)
  const periodLabel = period?.period_mode === 'custom'
    ? `${period.period_from} — ${period.period_to}`
    : `за ${period?.period_days ?? 7} дней`
  return {
    label: 'Товары Яндекс Маркета', page, size, onSize: setSize, onPage: setPage,
    scale, tableScale, rows, selectedKey: selected?.key, onOpen, sort, resetSort: true, comment: comments.field,
    onSort(id, direction) {
      onSort(direction ? {id, direction} : null)
      setPage(1)
    },
    product(row) {
      const price = row.calculation?.price?.with_spp
      return {...row, age: row.isNew === null ? 'Не проверен' : undefined,
        detailsLoading: !ready.catalog, loading: !ready.catalog, priceLoading: !ready.calculations,
        storeLoading: !ready.context && !row.catalog?.store_name,
        price: price == null ? undefined : format(price, '₽'), estimated: !!row.calculation?.price_check?.buyer_estimated}
    },
    read(row, id) {
      const [key, index] = id.split(':')
      return {formatted: row.metrics[key]?.[Number(index)] ?? '—', title: row.issues[key]?.[Number(index)],
        loading: !columnReady(ready, id)}
    },
    groups: groups.map(({key, label, columns, indices}) => {
      const nested = columns.length > 1
      return {
        key, nested, label: key === 'actual' ? 'Экономика ' + periodLabel : key === 'advertising' ? 'Реклама ' + periodLabel : label,
        columns: indices.map(index => {
          const column = columns[index]
          const id = key + ':' + index
          const numeric = nested && !column.text
          const available = columnReady(ready, id)
          const gaps = available && nested && rows.filter(row => row.issues[key]?.[index] || row.metrics[key]?.[index] === '—').length
          return {
            id, label: column.label, help: column.help, kind: kinds[id], disabled: !available,
            shortLabel: id === 'tag:3' ? 'Сток до' : undefined,
            hyphenatedLabel: column.hyphenatedLabel,
            ...sizing(column.width, key === 'comments'),
            total: nested ? {formatted: (rows.length && summary[key][index]) || '—', loading: !available && (loadingRows || !!rows.length),
              title: gaps ? 'Неполные данные по товарам: ' + gaps : undefined} : undefined,
            filter: {
              values() {
                const values = source.filter(row => matches(row, id)).map(row => value(row, id))
                return [...new Set(values)].sort((a, b) => compareValues(a, b, numeric, 1))
              },
              selection: filters[id] ?? null,
              onApply(value) { onFilter(id, value); setPage(1) },
            },
          }
        }),
      }
    }),
    loading: loadingRows ? 'Загружаем данные Яндекс Маркета…' : undefined,
  }
}
