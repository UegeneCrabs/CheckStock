import { useEffect, useMemo, useRef, useState } from 'react'
import type { CSSProperties, MouseEvent, ReactNode, RefObject } from 'react'
import { Copy, Photo } from '../ozon/ui'
import type { AnalyzerData, AnalyzerRow } from './api'
import { columnHelp, columnLabel, days, formatCell, metrics, number, shortDate } from './tableModel'
import type { Column, TurnoverKey } from './tableModel'

const turnoverKeys: TurnoverKey[] = ['plan', 'fact', 'forecast', 'deviation', 'difference']
const turnoverLabels = ['ТО цель на день, ₽', 'ТО факт на данный момент, ₽', 'Прогнозируемый ТО на день, ₽', 'Отклонение, %', 'Разница, ₽']

export function StoreSummary({ ready, loading, rows, collapsed, onToggle }: {
  ready: boolean
  loading: boolean
  rows: AnalyzerRow[]
  collapsed: boolean
  onToggle: () => void
}) {
  const stores = useMemo(() => collapsed && rows.length
    ? [{ store: 'all', project: 'Все магазины', ...metrics.turnoverTotals(rows) }]
    : metrics.storeTurnover(rows), [collapsed, rows])
  const action = collapsed ? 'Развернуть по магазинам' : 'Свернуть до общего итога'
  return (
    <div className="store-summary-wrap">
      <table className="store-summary" aria-label="Товарооборот по магазинам">
        <thead><tr>
          <th scope="col">
            <button type="button" className="summary-toggle" aria-label={action} aria-expanded={!collapsed}
              aria-controls="store-summary" title={action} onClick={onToggle}>
              <span>Магазин</span><span aria-hidden="true">{collapsed ? '▾' : '▴'}</span>
            </button>
          </th>
          {turnoverLabels.map(label => <th key={label} scope="col">{label}</th>)}
        </tr></thead>
        <tbody id="store-summary">
          {stores.map(store => (
            <tr key={store.store} className={collapsed ? 'summary-total' : ''}>
              <th scope="row">{store.project}</th>
              {turnoverKeys.map(key => {
                const value = store[key]
                const sign = key === 'difference' && value !== null && value > 0 ? '+' : ''
                return <td key={key} className={turnoverTone(key, value)}
                  title={[store.partial[key] ? 'Известна только часть данных' : '', store.stale[key] ? 'Сохранённые данные' : ''].filter(Boolean).join('. ')}>
                  {key === 'deviation' ? formatCell(value, key) : sign + number(value, 2)}
                </td>
              })}
            </tr>
          ))}
          {!stores.length && <tr><td colSpan={6}>
            {ready ? 'Нет товаров по выбранным фильтрам' : loading ? 'Загрузка…' : '—'}
          </td></tr>}
        </tbody>
      </table>
    </div>
  )
}

function turnoverTone(key: string, value: number | null) {
  if ((key !== 'difference' && key !== 'deviation') || !value) return undefined
  return 'turnover-change ' + (value < 0 ? 'below' : 'above')
}

function toneClass(column: Column, extra = '') {
  return 'tone-' + column.group + (column.frozenLeft == null ? '' : ' frozen')
    + (column.type === 'spacer' ? ' spacer' : '') + (extra ? ' ' + extra : '')
}

function pinnedStyle(column: Column) {
  return column.frozenLeft == null ? undefined : { left: column.frozenLeft }
}

function OrderCount({ value, goal }: { value: number; goal: number | null }) {
  const progress = metrics.orderProgress(value, goal)
  if (!progress) return <span className="cell-main">{number(value)}</span>
  const difference = {
    over: 'Сверх цели: ' + number(progress.difference, 2) + ' шт.',
    under: 'Не хватает: ' + number(progress.difference, 2) + ' шт.',
    met: 'Цель выполнена',
  }[progress.state]
  return <span className={'order-badge ' + progress.state} style={{ '--order-split': progress.split + '%' } as CSSProperties}
    title={['Заказы: ' + number(value) + ' шт.', 'Цель на день: ' + number(goal, 2) + ' шт.', difference].join(' · ')}>
    {number(value)}
  </span>
}

function CellValue({ data, row, column, onOpen }: {
  data: AnalyzerData
  row: AnalyzerRow
  column: Column
  onOpen: (row: AnalyzerRow, day: string | null) => void
}) {
  const value = metrics.value(row, column)
  const type = column.type
  const index = column.idx ?? 0
  const noteDay = data.week[index]
  const product = <button type="button" className="product-name" title={row.name} onClick={() => onOpen(row, null)}>{row.name}</button>
  const photo = <Photo name={row.name} src={row.image} className="thumb analyzer-photo" />

  if (type === 'product') return (
    <div className="product">
      {photo}
      <div>
        {product}
        <div className="product-meta"><span>Ozon</span><Copy text={row.article} label="Копировать артикул" /></div>
        <div className="product-barcode">{row.barcode}</div>
      </div>
    </div>
  )
  if (type === 'name') return product
  if (type === 'photo') return photo
  if (type === 'spacer') return null
  if (type === 'project') return <span className="project"><i />{value}</span>
  if (type === 'person' && typeof value === 'string' && value) return <span className="person"><i>{value[0]}</i>{value}</span>
  if (type === 'code' && typeof value === 'string' && value) return <span className={value.toUpperCase() === 'NEW' ? 'code new' : 'code'}>{value}</span>
  if (type === 'text' || type === 'person' || type === 'code') return value || '—'
  if (type === 'goal') return (
    <>
      <div className="goal" title={metrics.metricHelp(row, 'goal', { marketplace: 'OZON' }, row.goal == null)}>
        {number(row.goal)}<span>/</span>{number(row.dayGoal, 1)} шт
      </div>
      <span className="stock-status">{[row.stockStatus, row.stockEnds].filter(item => item != null && item !== '').join(' · ')}</span>
    </>
  )
  if (type === 'note') {
    if (!value && noteDay !== data.today) return null
    const label = (value ? 'Записи ' : 'Добавить запись ') + days[index] + ': ' + row.name
    return <button className={'cell-note' + (value ? '' : ' empty')} type="button"
      aria-label={label} onClick={() => onOpen(row, noteDay)}>
      <span className="note-content">{value || '+ Добавить запись'}</span>
    </button>
  }

  const help = metrics.metricHelp(row, column.key, { marketplace: 'OZON' }, value == null)
  const marker = metrics.qualityLabel(metrics.metricQuality(row, column.key))
  const amount = typeof value === 'number' ? value : null
  const stockHelp = 'Сток / среднесуточные заказы за ' + shortDate(data.stockPreviousFrom) + '–' + shortDate(data.stockPreviousTo)
  const stockDays = row.stockDays == null
    ? row.stockOrdersComplete && row.stockDailyOrders === 0 ? 'Нет заказов за прошлую неделю' : 'Запас дней: нет данных'
    : '≈ ' + number(row.stockDays, 1) + ' дней запаса' + (row.stockPartial ? ' · известная часть' : '')

  return (
    <span className="analyzer-cell-value" title={help || undefined}>
      {amount == null ? <span className="empty-value">—</span>
        : type === 'day' ? <OrderCount value={amount} goal={row.dayGoal} />
        : type === 'rating' ? <><span className="rating">★</span> <strong>{number(amount, 1)}</strong></>
        : <span className={turnoverTone(column.key, amount) ?? (type === 'roi' && amount !== 0
          ? 'cell-main ' + (amount < 0 ? 'negative' : 'positive') : 'cell-main')}>{formatCell(amount, type)}</span>}
      {marker && <span className="cell-sub">{marker}</span>}
      {type === 'stock' && amount !== null && <span className="cell-sub"
        title={stockHelp + '. ' + metrics.metricHelp(row, 'stockDays', { marketplace: 'OZON' }, row.stockDays == null)}>
        {stockDays}
      </span>}
    </span>
  )
}

interface HeaderGroup {
  column: Column
  count: number
}

function groupHeaders(columns: Column[]) {
  const groups: HeaderGroup[] = []
  for (const column of columns) {
    const last = groups.at(-1)
    if (last?.column.group === column.group && last.column.frozenLeft == null && column.frozenLeft == null) {
      last.count++
    } else {
      groups.push({ column, count: 1 })
    }
  }
  return groups
}

export function AnalyzerTable({ data, columns, visible, filtered, busy, scroll, selectedId, filters,
  activeFilter, sort, direction, onRow, onFilter, empty }: {
  data: AnalyzerData
  columns: Column[]
  visible: AnalyzerRow[]
  filtered: AnalyzerRow[]
  busy: boolean
  scroll: RefObject<HTMLDivElement | null>
  selectedId?: string
  filters: Record<number, Set<string>>
  activeFilter?: number
  sort: number
  direction: 1 | -1
  onRow: (row: AnalyzerRow, day: string | null) => void
  onFilter: (column: Column, event: MouseEvent<HTMLButtonElement>) => void
  empty: ReactNode
}) {
  const header = useMemo(() => groupHeaders(columns), [columns])
  const totals = useMemo(() => columns.map(column => metrics.summaryDetails(filtered, column)), [columns, filtered])
  return (
    <div className="scroll" ref={scroll} aria-label="Таблица с горизонтальной прокруткой" tabIndex={0} aria-busy={busy}>
      <table id="table" aria-label="Анализатор товаров Ozon"
        style={{ width: columns.reduce((width, column) => width + column.width, 0) }}>
        <colgroup>{columns.map(column => <col key={column.index} style={{ width: column.width }} />)}</colgroup>
        <thead>
          <tr className="group">{header.map(({ column, count }) => (
            <th key={column.index} colSpan={count} scope="colgroup" className={toneClass(column)}
              style={pinnedStyle(column)}>
              {column.frozenLeft != null && column.key === 'code' ? 'Код' : metrics.groups[column.group]}
            </th>
          ))}</tr>
          <tr className="heads">{columns.map(column => {
            const label = columnLabel(column, data)
            return (
              <th key={column.index} scope="col" data-column-group={column.group} className={toneClass(column)}
                style={pinnedStyle(column)} title={columnHelp(column, data)}
                aria-label={column.type === 'day' ? 'Заказы ' + label : column.type === 'note' ? 'Записи ' + label : label}
                aria-sort={sort === column.index ? direction === 1 ? 'ascending' : 'descending' : undefined}>
                <span className="analyzer-column-label">{label}</span>
                {column.type !== 'spacer' && <button type="button" aria-label={'Фильтр и сортировка: ' + label}
                  title={'Фильтр и сортировка: ' + label} className={'tf-btn' + (filters[column.index] ? ' tf-btn--active' : '')}
                  aria-expanded={activeFilter === column.index} onClick={event => onFilter(column, event)}>⇅</button>}
              </th>
            )
          })}</tr>
          <tr className="totals">{columns.map((column, index) => {
            const total = totals[index]
            const status = metrics.qualityLabel(total)
            return (
              <th key={column.index} className={toneClass(column)} style={pinnedStyle(column)}
                title={metrics.qualityHelp(total) || 'Итоги по всем отфильтрованным товарам; неизвестные значения не включены'}>
                {index === 0 ? 'Итого · ' + filtered.length
                  : total.value == null && !status ? null : <span className={turnoverTone(column.key, total.value)}>
                    {formatCell(total.value, column.type)}{status && <span className="cell-sub">{status}</span>}
                  </span>}
              </th>
            )
          })}</tr>
        </thead>
        <tbody>{visible.map(row => (
          <tr key={row.id} className={selectedId === row.id ? 'selected' : undefined}>
            {columns.map(column => (
              <td key={column.index} style={pinnedStyle(column)} className={toneClass(column,
                ['product', 'person', 'name', 'text', 'note', 'goal'].includes(column.type) ? 'text'
                  : ['project', 'code', 'photo', 'day'].includes(column.type) ? 'center' : '')}>
                <CellValue data={data} row={row} column={column} onOpen={onRow} />
              </td>
            ))}
          </tr>
        ))}</tbody>
      </table>
      {!visible.length && empty}
    </div>
  )
}

function popoverPosition(anchor: HTMLElement, width: number) {
  const rect = anchor.getBoundingClientRect()
  return {
    left: Math.max(8, Math.min(rect.right - width, window.innerWidth - width - 8)),
    top: Math.min(rect.bottom + 5, Math.max(8, window.innerHeight - Math.min(290, window.innerHeight / 2) - 8)),
  }
}

export function ColumnFilter({ column, label, rows, selected, anchor, apply, sort, close }: {
  column: Column
  label: string
  rows: AnalyzerRow[]
  selected?: Set<string>
  anchor: HTMLButtonElement
  apply: (values: Set<string> | null) => void
  sort: (direction: 1 | -1) => void
  close: () => void
}) {
  const options = useMemo(() => [...new Set(rows.map(row => metrics.filterValue(row, column)))]
    .sort((left, right) => left.localeCompare(right, 'ru', { numeric: true })), [column, rows])
  const [values, setValues] = useState(() => new Set(selected ?? options))
  const [search, setSearch] = useState('')
  const popup = useRef<HTMLDivElement>(null)
  const firstAction = useRef<HTMLButtonElement>(null)
  const shown = options.filter(value => (value || 'Пусто').toLocaleLowerCase('ru').includes(search.toLocaleLowerCase('ru').trim()))
  const numeric = metrics.numeric(column)

  useEffect(() => { firstAction.current?.focus({ preventScroll: true }) }, [])

  return (
    <div className="analyzer-filter-popover" role="dialog" aria-label={'Фильтр: ' + label} ref={popup}
      style={popoverPosition(anchor, Math.min(270, window.innerWidth - 16))}
      onBlur={event => {
        const next = event.relatedTarget
        if (next instanceof Node && !popup.current?.contains(next) && next !== anchor) close()
      }}>
      <div className="analyzer-popover-actions">
        <button type="button" className="button" ref={firstAction} onClick={() => sort(1)}>
          {numeric ? 'По возрастанию' : 'Сортировать А → Я'}
        </button>
        <button type="button" className="button" onClick={() => sort(-1)}>
          {numeric ? 'По убыванию' : 'Сортировать Я → А'}
        </button>
      </div>
      <input type="search" aria-label="Поиск значений" placeholder="Поиск значений" value={search}
        onChange={event => setSearch(event.currentTarget.value)} />
      <div className="analyzer-popover-actions">
        <button type="button" className="button" onClick={() => setValues(new Set(options))}>Выбрать все</button>
        <button type="button" className="button" onClick={() => setValues(new Set())}>Снять все</button>
      </div>
      <div className="analyzer-filter-values">
        {shown.map(value => <label key={value}><input type="checkbox" checked={values.has(value)} onChange={event => {
          const next = new Set(values)
          if (event.currentTarget.checked) next.add(value)
          else next.delete(value)
          setValues(next)
        }} />{value || 'Пусто'}</label>)}
        {!shown.length && <span>Нет значений</span>}
      </div>
      <div className="analyzer-popover-actions">
        <button type="button" className="button" onClick={() => apply(null)}>Сбросить</button>
        <button type="button" className="button primary" onClick={() => apply(options.every(value => values.has(value)) ? null : values)}>
          Применить
        </button>
      </div>
    </div>
  )
}
