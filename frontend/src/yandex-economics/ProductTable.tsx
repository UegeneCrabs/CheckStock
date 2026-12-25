import { useState } from 'react'
import { useColumnSizing } from '../unit-economics/columnSettings'
import type { TableColumn, TableProps as SharedProps } from '../unit-economics/tableModel'
import type { Period } from './api'
import { columnValue, compareValues, type VisibleGroup, type Filters, type Sort } from './columns'
import { format, totals } from './products'
import type { Product } from './products'

export type Listing = { status: 'filled' | 'loading' | 'empty' } | { status: 'error'; message: string }

export type ListingProps = {
  preferenceKey?: string
  scale: number
  tableScale: number
  groups: VisibleGroup[]
  sort: Sort
  onSort: (sort: Sort) => void
  filters: Filters
  onFilter: (id: string, value: ReadonlySet<string> | null) => void
  listing: Listing
  rows: Product[]
  selected: Product | null
  period?: Period
  onRetry: () => void
  onOpen: (product: Product, trigger: HTMLButtonElement) => void
}

const kinds: Record<string, TableColumn['kind']> = {
  'product:0': 'product', 'comments:0': 'comment', 'newness:0': 'newness',
  'current:1': 'roi', 'actual:2': 'roi', 'advertising:0': 'drr',
  'stock:1': 'fbs', 'stock:2': 'fbo', 'stock:3': 'warehouse',
  'tag:2': 'status', 'tag:3': 'text', 'tag:4': 'code',
}

export function useProductTable({
  preferenceKey, scale, tableScale, groups, filters, onFilter, sort, onSort, listing, rows: source, selected, onOpen, onRetry,
  period,
}: ListingProps): SharedProps<Product> {
  const [page, setPage] = useState(1)
  const [size, setSize] = useState(20)
  const sizing = useColumnSizing(scale, preferenceKey)
  const selections = Object.entries(filters)
  const matches = (row: Product, except?: string) => selections.every(([id, selected]) =>
    id === except || !selected || selected.has(columnValue(row, id)))
  const rows = source.filter(row => matches(row))
  if (sort) {
    const [key, index] = sort.id.split(':')
    const group = groups.find(group => group.key === key)
    const numeric = !!group && group.columns.length > 1 && !group.columns[Number(index)].text
    rows.sort((a, b) => compareValues(columnValue(a, sort.id), columnValue(b, sort.id), numeric, sort.direction))
  }

  const summary = totals(rows)
  const periodLabel = period?.period_mode === 'custom'
    ? `${period.period_from} — ${period.period_to}`
    : `за ${period?.period_days ?? 7} дней`
  const disabled = listing.status === 'loading' || listing.status === 'error'
  return {
    label: 'Товары Яндекс Маркета', page, size, onSize: setSize, onPage: setPage,
    scale, tableScale, rows, selectedKey: selected?.key, onOpen, sort, resetSort: true,
    onSort(id, direction) {
      onSort(direction ? {id, direction} : null)
      setPage(1)
    },
    product(row) {
      const price = row.calculation.price?.with_spp
      return {...row, age: row.isNew === null ? 'Не проверен' : undefined,
        price: price == null ? undefined : format(price, '₽'), estimated: !!row.calculation.price_check?.buyer_estimated}
    },
    read(row, id) {
      const [key, index] = id.split(':')
      return {formatted: row.metrics[key]?.[Number(index)] ?? '—', title: row.issues[key]?.[Number(index)]}
    },
    groups: groups.map(({key, label, columns, indices}) => {
      const nested = columns.length > 1
      return {
        key, nested, label: key === 'actual' ? 'Экономика ' + periodLabel : key === 'advertising' ? 'Реклама ' + periodLabel : label,
        columns: indices.map(index => {
          const column = columns[index]
          const id = key + ':' + index
          const numeric = nested && !column.text
          const gaps = nested && rows.filter(row => row.issues[key]?.[index] || row.metrics[key]?.[index] === '—').length
          return {
            id, label: column.label, help: column.help, kind: kinds[id], disabled,
            shortLabel: id === 'tag:3' ? 'Сток до' : undefined,
            ...sizing(column.width, key === 'comments'),
            total: nested ? {formatted: (rows.length && summary[key][index]) || '—',
              title: gaps ? 'Неполные данные по товарам: ' + gaps : undefined} : undefined,
            filter: {
              values() {
                const values = source.filter(row => matches(row, id)).map(row => columnValue(row, id))
                return [...new Set(values)].sort((a, b) => compareValues(a, b, numeric, 1))
              },
              selection: filters[id] ?? null,
              onApply(value) { onFilter(id, value); setPage(1) },
            },
          }
        }),
      }
    }),
    loading: listing.status === 'loading' ? 'Загружаем данные Яндекс Маркета…' : undefined,
    error: listing.status === 'error' ? {title:'Не удалось загрузить данные Яндекс Маркета', message:listing.message, retry:onRetry} : undefined,
  }
}
