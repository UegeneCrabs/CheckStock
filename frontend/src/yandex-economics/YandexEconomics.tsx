import { useEffect, useMemo, useRef, useState } from 'react'
import { useLocation, useNavigate } from 'react-router'
import { base, calculationPath, useYandexResource } from './api'
import type { Calculations, Catalog, Stock, Store } from './api'
import { columnGroups } from './columns'
import { combine } from './products'
import type { Product } from './products'
import { ProductDrawer } from './ProductDrawer'
import { ProductTable } from './ProductTable'
import type { Listing } from './ProductTable'
import './yandex-economics.css'

const styles = [
  '/static/common/table-filter.css',
  '/static/economics/shared/dashboard.css?v=20261214-report-date',
  '/static/common/report-date.css?v=20261214-report-date',
  '/static/economics/shared/categories.css?v=20261020',
  '/static/economics/yandex/calculator.css?v=20261020-category-picker',
]

const presets = ['7', '14', '30']
const segments = [['all', 'Все'], ['negative', 'Товары в минус'], ['new', 'Новинки']] as const
type Segment = typeof segments[number][0]

function dateLabel(date: string) {
  return /^\d{4}-\d\d-\d\d$/.test(date) ? date.split('-').reverse().join('.') : date
}

function isoDate(date: string) {
  const input = date.trim()
  if (/^\d{4}-\d\d-\d\d$/.test(input)) return input
  return /^\d\d\.\d\d\.\d{4}$/.test(input) ? input.split('.').reverse().join('-') : ''
}

function DateField({ label, shortLabel, value, onChange }: {
  label: string; shortLabel: string; value: string; onChange: (value: string) => void
}) {
  const picker = useRef<HTMLInputElement>(null)
  return <label>
    <span aria-hidden="true">{shortLabel}</span>
    <span className="report-date">
      <input type="text" inputMode="numeric" placeholder="дд.мм.гггг" aria-label={label}
        value={value} onChange={event => onChange(event.target.value)} />
      <input ref={picker} type="date" tabIndex={-1} aria-hidden="true" value={isoDate(value)} onChange={event =>
        onChange(dateLabel(event.target.value))} />
      <button type="button" aria-label={`Открыть календарь: ${label}`} onClick={() => picker.current?.showPicker?.()} />
    </span>
  </label>
}

function PeriodFields({ period, from, to, onApply }: {
  period: string; from: string; to: string; onApply: (period: string, from?: string, to?: string) => void
}) {
  const [draft, setDraft] = useState(period)
  const [start, setStart] = useState(dateLabel(from))
  const [end, setEnd] = useState(dateLabel(to))
  return <>
    <label className="ue1c-period-select">
      <span>Период</span>
      <select className="ue1c-select" aria-label="Период экономики" value={draft}
        onChange={event => {
          const next = event.target.value
          setDraft(next)
          if (next !== 'custom') onApply(next)
        }}>
        <option value="7">7 дней</option>
        <option value="14">14 дней</option>
        <option value="30">30 дней</option>
        <option value="custom">Свои даты</option>
      </select>
    </label>
    <form className="ue1c-period-range" aria-label="Диапазон экономики и рекламы" hidden={draft !== 'custom'}
      onSubmit={event => {
        event.preventDefault()
        if (isoDate(start) && isoDate(end)) onApply('custom', isoDate(start), isoDate(end))
      }}>
      <DateField shortLabel="С" label="Начало периода" value={start} onChange={setStart} />
      <span className="ue1c-period-separator" aria-hidden="true">—</span>
      <DateField shortLabel="По" label="Конец периода" value={end} onChange={setEnd} />
      <button className="ue1c-period-apply" type="submit" disabled={!isoDate(start) || !isoDate(end)}>Применить</button>
    </form>
  </>
}

function ColumnSettings() {
  const [open, setOpen] = useState(false)
  return <div className="ue1c-column-settings">
    <button className="ue1c-ghost-button" type="button" aria-controls="yandex-column-panel"
      aria-expanded={open} onClick={() => setOpen(!open)}>Колонки</button>
    <div className="ue1c-column-panel" id="yandex-column-panel" role="region" aria-labelledby="yandex-column-title" hidden={!open}>
      <strong id="yandex-column-title">Порядок и видимость</strong>
      {columnGroups.map(({ key, label }) => <div className="ue1c-column-option" key={key}>
        <label><input type="checkbox" defaultChecked disabled />{label}</label>
      </div>)}
    </div>
  </div>
}

export default function YandexEconomics() {
  const location = useLocation()
  const navigate = useNavigate()
  const query = new URLSearchParams(location.search)
  const from = query.get('date_from') ?? ''
  const to = query.get('date_to') ?? ''
  const preset = query.get('period_days') ?? '7'
  const normalizedPreset = /^[+-]?\d+$/.test(preset.trim()) ? String(Number(preset)) : '7'
  const mode = query.has('date_from') || query.has('date_to') ? 'custom'
    : presets.includes(normalizedPreset) ? normalizedPreset : '7'
  const periodQuery = new URLSearchParams()
  if (mode === 'custom') {
    for (const key of ['date_from', 'date_to']) {
      if (query.has(key)) periodQuery.set(key, query.get(key)!)
    }
  } else {
    periodQuery.set('period_days', preset)
  }
  const period = periodQuery.toString()
  const catalog = useYandexResource<{ products: Catalog[] }>(base)
  const stock = useYandexResource<{ stock: Stock[] }>(base + '/stock')
  const calculations = useYandexResource<Calculations>(calculationPath(period))
  const context = useYandexResource<{ stores: Store[] }>('/api/ui/context')
  const [search, setSearch] = useState('')
  const [store, setStore] = useState('')
  const [segment, setSegment] = useState<Segment>('all')
  const [selected, setSelected] = useState<Product | null>(null)
  const trigger = useRef<HTMLButtonElement | null>(null)
  const searchInput = useRef<HTMLInputElement>(null)
  const contextStores = context.state.status === 'ready' ? context.state.data.stores : undefined
  const stores = useMemo(() => contextStores?.filter(item => item.marketplaces.includes('YANDEX MARKET')) ?? [], [contextStores])
  const activePeriod = calculations.state.status === 'ready' ? calculations.state.data : undefined
  const selectedPeriod = activePeriod?.period_mode === 'preset' ? String(activePeriod.period_days) : mode
  const products = catalog.state.status === 'ready' ? catalog.state.data.products : undefined
  const quantities = stock.state.status === 'ready' ? stock.state.data.stock : undefined
  const rows = useMemo(() => activePeriod && products && quantities
    ? combine(activePeriod.calculations, products, quantities, stores) : [], [activePeriod, products, quantities, stores])

  useEffect(() => {
    document.title = 'CheckStock — Юнит-экономика 1С — Яндекс Маркет'
  }, [])

  function setPeriod(value: string, start?: string, end?: string) {
    query.delete('date_from')
    query.delete('date_to')
    if (value === 'custom' && start && end) {
      query.set('date_from', start)
      query.set('date_to', end)
    } else {
      query.set('period_days', value)
    }
    const search = '?' + query.toString()
    if (search !== location.search) void navigate({ pathname: location.pathname, search, hash: location.hash })
  }

  function open(product: Product, button: HTMLButtonElement) {
    trigger.current = button
    setSelected(product)
  }

  function close() {
    setSelected(null)
    if (trigger.current?.isConnected) trigger.current.focus()
    else if (selected) {
      const opener = [...document.querySelectorAll<HTMLButtonElement>('.yandex-economics .ue1c-product-name')]
        .find(button => button.dataset.productKey === selected.key)
      const fallback = opener ?? searchInput.current
      fallback?.focus()
    }
  }

  const term = search.trim().toLocaleLowerCase('ru')
  const filtered = rows.filter(row =>
    (!store || row.storeSlug === store)
    && (segment !== 'new' || row.isNew)
    && (segment !== 'negative' || (row.calculation.economics_7d?.margin != null &&
      Number(row.calculation.economics_7d.margin) < 0))
    && (!term || [row.title, row.article, row.barcode, row.store, row.rating, row.reviews, ...Object.values(row.metrics).flat()]
      .some(value => value.toLocaleLowerCase('ru').includes(term))),
  )
  const resources = [catalog, stock, calculations, context]
  const failed = resources.find(resource => resource.state.status === 'error')
  const error = failed?.state.status === 'error' ? failed.state.error : null
  const listing: Listing = failed
    ? { status: 'error', message: error instanceof Error ? error.message : 'Повторите попытку.' }
    : resources.some(resource => resource.state.status === 'loading') ? { status: 'loading' }
      : { status: filtered.length ? 'filled' : 'empty' }

  return <div className="content--unit-1c yandex-economics">
    {styles.map(href => <link key={href} rel="stylesheet" href={href} />)}
    <section className={`ue1c-page is-yandex-economics has-totals${selected ? ' has-detail' : ''}`}
      aria-label="Юнит-экономика Яндекс Маркет">
      <div className="ue1c-toolbar">
        <label className="ue1c-field ue1c-search-field">
          <span aria-hidden="true">⌕</span>
          <input type="search" placeholder="Поиск по всем столбцам" aria-label="Поиск по всем столбцам таблицы"
            autoComplete="off" value={search} ref={searchInput} onChange={event => setSearch(event.target.value)} />
        </label>
        <select className="ue1c-select" aria-label="Магазин" value={store} onChange={event => setStore(event.target.value)}>
          <option value="">Все магазины</option>
          {stores.map(({ slug, name }) => <option key={slug} value={slug}>{name}</option>)}
        </select>
        <div className="ue1c-segments" role="group" aria-label="Фильтр состояния">
          {segments.map(([value, label]) => <button key={value} type="button"
            className={`ue1c-segment${segment === value ? ' is-active' : ''}`} aria-pressed={segment === value}
            onClick={() => setSegment(value)}>{label}</button>)}
        </div>
        <PeriodFields key={period + ':' + selectedPeriod} period={selectedPeriod} from={from} to={to} onApply={setPeriod} />
        <ColumnSettings />
      </div>
      <ProductTable key={JSON.stringify([search, store, segment])} listing={listing}
        rows={listing.status === 'filled' ? filtered : []} selected={selected} onOpen={open} period={activePeriod}
        onRetry={() => resources.filter(resource => resource.state.status === 'error').forEach(resource => resource.retry())} />
      {selected && <ProductDrawer key={selected.key} product={selected} period={period} onClose={close} />}
    </section>
  </div>
}
