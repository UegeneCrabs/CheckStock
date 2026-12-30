import { useMemo, useRef, useState } from 'react'
import { useLocation, useNavigate } from 'react-router'
import { base, calculationPath, catalogPath, turnoverPath, useYandexResource } from './api'
import type { Calculations, Catalog, Stock, Store, Turnovers } from './api'
import { panelOptions, type Preferences } from '../unit-economics/columnSettings'
import { presets } from '../unit-economics/period'
import { yandexProductFilter } from '../unit-economics/productFilters'
import { EconomicsLayout, EconomicsPage } from '../unit-economics/EconomicsLayout'
import { Toolbar } from '../unit-economics/Toolbar'
import { savePreference } from '../preferences'
import { columnGroups, labels, preferences, visibleGroups, type Filters, type Sort } from './columns'
import { combine } from './products'
import type { Product } from './products'
import { ProductDrawer } from './ProductDrawer'
import { ProductTable } from '../unit-economics/ProductTable'
import { Failure } from '../unit-economics/ui'
import { WarehouseError } from '../layout/WarehouseError'
import { columnReady, useProductTable, type ListingProps } from './ProductTable'
import { useProductComments } from './useProductComments'

const styles = ['yandex/calculator.css?v=20261020-category-picker']

type Segment = typeof yandexProductFilter.options[number]['value']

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
  const catalog = useYandexResource<{ products: Catalog[] }>(catalogPath)
  const turnover = useYandexResource<Turnovers>(turnoverPath(period))
  const stock = useYandexResource<{ stock: Stock[] }>(base + '/stock')
  const calculations = useYandexResource<Calculations>(calculationPath(period))
  const context = useYandexResource<{ stores: Store[] }>('/api/ui/context')
  const comments = useProductComments()
  const [search, setSearch] = useState('')
  const [store, setStore] = useState('')
  const [segment, setSegment] = useState<Segment>('all')
  const [selected, setSelected] = useState<Product | null>(null)
  const trigger = useRef<HTMLButtonElement | null>(null)
  const searchInput = useRef<HTMLInputElement>(null)
  const contextStores = context.state.status === 'ready' ? context.state.data.stores : undefined
  const stores = useMemo(() => contextStores?.filter(item => item.marketplaces.includes('YANDEX MARKET')) ?? [], [contextStores])
  const activePeriod = turnover.state.status === 'ready' ? turnover.state.data : undefined
  const selectedPeriod = activePeriod?.period_mode === 'preset' ? String(activePeriod.period_days) : mode
  const products = catalog.state.status === 'ready' ? catalog.state.data.products : undefined
  const quantities = stock.state.status === 'ready' ? stock.state.data.stock : undefined
  const computed = calculations.state.status === 'ready' ? calculations.state.data.calculations : undefined
  const rows = useMemo(() => activePeriod
    ? combine(activePeriod.turnovers, computed ?? [], products ?? [], quantities ?? [], stores) : [],
  [activePeriod, computed, products, quantities, stores])
  const ready = {
    turnover: !!activePeriod, calculations: !!computed, catalog: !!products, stock: !!quantities, context: !!contextStores,
    comments: comments.ready,
  }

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
    && (segment !== 'negative' || (row.calculation?.economics_7d?.margin != null &&
      Number(row.calculation.economics_7d.margin) < 0))
    && (!term || [row.title, row.article, row.barcode, row.store, row.rating, row.reviews, comments.text(row.key),
      ...Object.values(row.metrics).flat()]
      .some(value => value.toLocaleLowerCase('ru').includes(term))),
  )
  const resources = [catalog, turnover, stock, calculations, context]
  const [retryMessage, setRetryMessage] = useState<string>()
  const failed = resources.flatMap(resource => resource.state.status === 'error'
    ? [{ error: resource.state.error, retry: resource.retry }] : [])
  const messages = failed.map(({ error }) => error instanceof Error && !(error instanceof TypeError) && error.message
    ? error.message : 'Проверьте подключение и попробуйте ещё раз.')
  const message = [...new Set(messages)].join(' ')
  const waiting = resources.some(resource => resource.state.status === 'loading')
  if (retryMessage && !waiting) setRetryMessage(undefined)
  const detail = message || (waiting && retryMessage)

  function retryFailed() {
    setRetryMessage(message)
    failed.forEach(resource => resource.retry())
  }
  const pendingFilter = rows.length > 0 && ((segment === 'new' && !ready.catalog) ||
    (segment === 'negative' && !ready.calculations) ||
    Object.entries(filters).some(([id, value]) => value && !columnReady(ready, id)))
  const pendingSearch = rows.length > 0 && term !== '' && !filtered.length && (waiting || comments.loading)
  const loadingRows = !ready.turnover || pendingFilter || pendingSearch

  return <EconomicsLayout marketplace="Яндекс Маркет" className="yandex-economics" styles={styles}>
    <EconomicsPage label="Юнит-экономика Яндекс Маркет" className="is-yandex-economics" hasDetail={!!selected} calculatorScale={prefs.calculatorScale}>
      <Toolbar search={search} searchRef={searchInput} onSearch={setSearch}
        store={store} stores={stores} allStores="" onStore={setStore}
        period={selectedPeriod} query={query} applied={activePeriod}
        loading={turnover.state.status === 'loading'} onApply={setPeriod}
        filter={{
          ...yandexProductFilter, value: segment,
          onChange: ({ value }) => setSegment(value),
        }}
        columns={{ id: 'yandex-column-panel', groups: columnGroups, ...panelOptions(prefs, labels, saveColumns, true) }} />
      {detail && <WarehouseError title="Не удалось загрузить данные Яндекс Маркета"
        detail={detail} onRetry={failed.length ? retryFailed : undefined} />}
      {comments.error && <Failure error={new Error('Не удалось загрузить комментарии. ' + comments.error.message)}
        retry={comments.retry} />}
      <ProductListing key={JSON.stringify([search, store, segment, period])} hidden={!!detail}
        preferenceKey={userId == null ? undefined : preferenceKey}
        scale={prefs.scale} tableScale={prefs.tableScale} groups={groups} sort={sort} onSort={setSort}
        filters={filters} onFilter={(id, value) => setFilters({ ...filters, [id]: value })}
        ready={ready} loadingRows={loadingRows} rows={loadingRows ? [] : filtered} comments={comments}
        selected={selected} onOpen={open} period={activePeriod} />
      {selected && <ProductDrawer key={selected.key} product={rows.find(row => row.key === selected.key) ?? selected}
        period={period} onClose={close} />}
    </EconomicsPage>
  </EconomicsLayout>
}

function ProductListing(props: ListingProps & { hidden: boolean }) {
  const table = useProductTable(props)
  return props.hidden ? null : <ProductTable {...table} />
}
