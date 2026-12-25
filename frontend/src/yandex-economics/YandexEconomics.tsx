import { useMemo, useRef, useState } from 'react'
import { useLocation, useNavigate } from 'react-router'
import { base, calculationPath, useYandexResource } from './api'
import type { Calculations, Catalog, Stock, Store } from './api'
import { panelOptions, type Preferences } from '../unit-economics/columnSettings'
import { presets } from '../unit-economics/period'
import { EconomicsLayout, EconomicsPage } from '../unit-economics/EconomicsLayout'
import { Toolbar } from '../unit-economics/Toolbar'
import { savePreference } from '../preferences'
import { columnGroups, labels, preferences, visibleGroups, type Filters, type Sort } from './columns'
import { combine } from './products'
import type { Product } from './products'
import { ProductDrawer } from './ProductDrawer'
import { ProductTable } from '../unit-economics/ProductTable'
import { useProductTable, type Listing, type ListingProps } from './ProductTable'
import './yandex-economics.css'

const styles = ['yandex/calculator.css?v=20261020-category-picker']

const segments = [
  { value: 'all', label: 'Все' },
  { value: 'negative', label: 'Товары в минус' },
  { value: 'new', label: 'Новинки' },
] as const
type Segment = typeof segments[number]['value']

export default function YandexEconomics({ userId }: { userId?: number }) {
  const preferenceKey = 'checkstock.unit-economics-yandex.columns.' + userId
  const [prefs, setPrefs] = useState(() => preferences(preferenceKey))
  const groups = visibleGroups(prefs)

  const [filters, setFilters] = useState<Filters>({})
  const [sort, setSort] = useState<Sort>(null)
  function saveColumns(next: Preferences) {
    setPrefs(next)
    const visible = new Set(visibleGroups(next).flatMap(({ key, indices }) => indices.map(index => key + ':' + index)))
    if (sort && !visible.has(sort.id)) setSort(null)
    setFilters(Object.fromEntries(Object.entries(filters).filter(([id]) => visible.has(id))))
    if (userId != null) savePreference(preferenceKey, next)
  }

  const location = useLocation()
  const navigate = useNavigate()
  const query = new URLSearchParams(location.search)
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

  function setPeriod(next: URLSearchParams) {
    const search = '?' + next.toString()
    if (search !== location.search) void navigate({ pathname: location.pathname, search, hash: location.hash })
  }

  function open(product: Product, button: HTMLButtonElement) {
    trigger.current = button
    setSelected(product)
  }

  function close() {
    setSelected(null)
    if (trigger.current?.isConnected) trigger.current.focus({ preventScroll: true })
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

  return <EconomicsLayout marketplace="Яндекс Маркет" className="yandex-economics" styles={styles}>
    <EconomicsPage label="Юнит-экономика Яндекс Маркет" className="is-yandex-economics" hasDetail={!!selected}>
      <Toolbar search={search} searchRef={searchInput} onSearch={setSearch}
        store={store} stores={stores} allStores="" onStore={setStore}
        period={selectedPeriod} query={query} applied={activePeriod}
        loading={calculations.state.status === 'loading'} onApply={setPeriod}
        filter={{
          kind: 'segments', label: 'Фильтр состояния', options: segments, value: segment,
          onChange: ({ value }) => setSegment(value),
        }}
        columns={{ id: 'yandex-column-panel', groups: columnGroups, ...panelOptions(prefs, labels, saveColumns) }} />
      <ProductListing key={JSON.stringify([search, store, segment, period])}
        preferenceKey={userId == null ? undefined : preferenceKey}
        scale={prefs.scale} tableScale={prefs.tableScale} groups={groups} sort={sort} onSort={setSort}
        filters={filters} onFilter={(id, value) => setFilters({ ...filters, [id]: value })}
        listing={listing} rows={listing.status === 'filled' ? filtered : []}
        selected={selected} onOpen={open} period={activePeriod}
        onRetry={() => resources.filter(resource => resource.state.status === 'error').forEach(resource => resource.retry())} />
      {selected && <ProductDrawer key={selected.key} product={selected} period={period} onClose={close} />}
    </EconomicsPage>
  </EconomicsLayout>
}

function ProductListing(props: ListingProps) {
  const table = useProductTable(props)
  return <ProductTable {...table} />
}
