import { columnLabels, columnSettings, visibleColumnGroups, type Preferences } from '../unit-economics/columnSettings'
import { readPreference } from '../preferences'
import type { Product } from './products'

export type ColumnGroup = {
  key: string
  label: string
  columns: { label: string; width: number; text?: boolean; help?: string; hyphenatedLabel?: string }[]
}

export const columnGroups: readonly ColumnGroup[] = [
  { key: 'product', label: 'Товар', columns: [{ label: 'Товар', width: 194 }] },
  { key: 'newness', label: 'Новинка', columns: [{ label: 'Новинка', width: 78 }] },
  { key: 'comments', label: 'Комментарии', columns: [{ label: 'Комментарии', width: 118 }] },
  { key: 'current', label: 'Текущая экономика', columns: [
    { label: 'Маржа на шт., ₽', width: 92, help: 'Потенциальная чистая прибыль с одной выкупленной единицы по текущим ценам, комиссиям, налогам и расходам за сегодняшний день.' },
    { label: 'ROI, %', width: 68 },
  ] },
  { key: 'actual', label: 'Экономика за период', columns: [
    { label: 'ТО, ₽', width: 102 }, { label: 'Маржа, ₽', width: 86 }, { label: 'ROI, %', width: 68 },
    { label: 'Доставлено, шт.', hyphenatedLabel: 'Достав\u00adлено, шт.', width: 88,
      help: 'Количество доставленных товаров по датам доставки из отчёта Яндекс Маркета.' },
  ] },
  { key: 'advertising', label: 'Реклама за период', columns: [
    { label: 'Общий ДРР, %', width: 84 }, { label: 'Затраты, ₽', width: 86 }, { label: 'CTR, %', width: 60 }, { label: 'CPC, ₽', width: 60 },
  ] },
  { key: 'tag', label: 'Тег', columns: [
    { label: 'Цель неделя', width: 66 }, { label: 'Цель день', width: 64 }, { label: 'Статус стока', width: 78, text: true },
    { label: 'Сток закончится', width: 86, text: true }, { label: 'Код товара', width: 78, text: true },
    { label: 'Факт прош. недели', width: 88 }, { label: 'План прош. недели', width: 88 },
  ] },
  { key: 'stock', label: 'Остатки', columns: [
    { label: 'Всего', width: 60 }, { label: 'FBS', width: 52 }, { label: 'FBO', width: 52 }, { label: 'ФФ', width: 48 },
    { label: 'Хватит, дней', width: 68 },
    { label: 'В пути на склады FBO', width: 90, help: 'Знак ≥ означает, что часть количеств пока неизвестна.' },
    { label: 'Доступно к продаже', width: 88, help: 'Доступный остаток FBS и FBY по данным Яндекс Маркета. Без резерва, ФФ и поставок в пути.' },
  ] },
]

export type VisibleGroup = ColumnGroup & { indices: number[] }

export const labels = columnLabels(columnGroups, (_, index, key) => key + ':' + index)

export function preferences(key: string): Preferences {
  return columnSettings(columnGroups, labels, readPreference(key, {}))
}

export function visibleGroups(prefs: Preferences): VisibleGroup[] {
  return visibleColumnGroups(columnGroups, prefs).map(({ group, ids }) => ({
    ...group,
    indices: ids ? ids.map(id => Number(id.split(':')[1])) : [0],
  }))
}

export type Filters = Record<string, ReadonlySet<string> | null>
export type Sort = { id: string; direction: number } | null

export function columnValue(row: Product, id: string) {
  const [key, index] = id.split(':')
  if (key === 'product') return [row.title, row.article, row.store, row.barcode].join(' · ')
  if (key === 'comments') return ''
  if (key === 'newness') return row.isNew === null ? 'Не проверен' : row.isNew ? 'Новинка' : 'Обычный'
  const value = row.metrics[key]?.[Number(index)]
  return value === '—' ? '' : value ?? ''
}

const collator = new Intl.Collator('ru', { numeric: true, sensitivity: 'base' })

export function compareValues(a: string, b: string, numeric: boolean, direction: number) {
  if (!a || !b) return Number(!a) - Number(!b)
  const amount = (text: string) => Number(text.replace(/[≥₽%\s]/g, '').replace(',', '.'))
  return direction * (numeric ? amount(a) - amount(b) : collator.compare(a, b))
}
