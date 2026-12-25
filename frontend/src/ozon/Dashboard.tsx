import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useLocation, useNavigate } from 'react-router'
import { useSession } from '../auth/session'
import { reactDataUrl } from '../browser-api'
import { ProductTable } from '../unit-economics/ProductTable'
import type { CommentState, TableColumn } from '../unit-economics/tableModel'
import { columnLabels, columnSettings, panelOptions, useColumnSizing, visibleColumnGroups, type Preferences } from '../unit-economics/columnSettings'
import { presets } from '../unit-economics/period'
import { ozonProductFilter } from '../unit-economics/productFilters'
import { EconomicsPage } from '../unit-economics/EconomicsLayout'
import { Toolbar } from '../unit-economics/Toolbar'
import { commentsUrl, ozon, productKey, request, write } from './api'
import type { Comment, Context, DashboardMetrics, Product, ReportPublication } from './api'
import { cancelResource, refreshAttachedResource, updateResource, useOzon, useResource } from './store'
import { columns, filterValues, groups, matchingRows, tableRows, totals } from './table'
import type { Column, Filters, Row } from './table'
import { format, readPreference, reason, savePreference } from './format'
import { ProductDrawer } from './ProductDrawer'

const statusOptions = ozonProductFilter.options
const namespace = 'checkstock.unit-economics-ozon'
const defaultSort = {id: 4, direction: -1}
const labels = columnLabels(groups, column => String(column.id))

declare global {
  interface Window {
    OzonReportUpdates: {
      watch(
        url: string,
        shown: () => ReportPublication | undefined,
        apply: (ready: ReportPublication, signal: AbortSignal) => Promise<void>,
        options?: { credentials: RequestCredentials; onUnauthorized: () => void },
      ): () => void
      newer(next?: ReportPublication, current?: ReportPublication): boolean
    }
  }
}

const byId = new Map(columns.map(column => [String(column.id), column]))

function visibleGroups(prefs: Preferences) {
  return visibleColumnGroups(groups, prefs).map(({ group, ids }) => ({
    ...group,
    nested: group.columns.length > 1,
    columns: ids ? ids.map(id => byId.get(id)!) : group.columns,
  }))
}

const kinds: Record<number, TableColumn['kind']> = {
  0: 'product', 1: 'comment', 23: 'newness', 3: 'roi', 6: 'roi', 7: 'drr',
  13: 'status', 14: 'text', 15: 'code', 19: 'fbs', 20: 'fbo', 21: 'warehouse',
}

type Draft = {value: string; pending?: boolean; error?: Error}

function useComments(ready: boolean, loading: boolean) {
  const [drafts, setDrafts] = useState<Record<string, Draft>>({})
  const saving = useRef(new Set<string>())

  async function save(key: string, product: Product, value: string) {
    if (saving.current.has(key)) return
    saving.current.add(key)
    setDrafts(current => ({...current, [key]: {value, pending: true}}))
    const session = useSession.getState().session
    try {
      const comment = await write<Comment>(commentsUrl, {store_slug: product.store_slug, article: product.article, text: value}, 'PUT')
      const current = useSession.getState().session
      if (session.status === 'authenticated' && current.status === 'authenticated' && session.profile.id === current.profile.id) {
        cancelResource('comments')
        updateResource<{comments: Comment[]}>('comments', (data) => ({
          comments: [...data.comments.filter((item) => productKey(item) !== productKey(comment)), comment],
        }))
      }
      setDrafts(previous => {
        const next = {...previous}
        delete next[key]
        return next
      })
    } catch (error) {
      setDrafts(current => ({...current, [key]: {value, error: error as Error}}))
    } finally {
      saving.current.delete(key)
    }
  }

  return ({product, comment}: Row): CommentState => {
    const key = productKey(product)
    const label = 'Комментарий к товару ' + product.name
    if (!ready) return {value: '', label, loading}
    const draft = drafts[key]
    return {
      label, value: draft?.value ?? comment, pending: draft?.pending, error: draft?.error,
      onChange: value => setDrafts(current => ({...current, [key]: {value}})),
      onBlur: () => {
        if (draft && !draft.pending && draft.value !== comment) void save(key, product, draft.value)
      },
    }
  }
}

export function Dashboard({context, userId}: {context: Context; userId: number}) {
  const location = useLocation()
  const navigate = useNavigate()
  const params = new URLSearchParams(location.search)
  const currentQuery = new URLSearchParams()
  for (const field of params.has('date_from') || params.has('date_to') ? ['date_from', 'date_to'] : ['period_days']) {
    const value = params.get(field)
    if (value !== null) currentQuery.set(field, value)
  }
  const custom = currentQuery.has('date_from') || currentQuery.has('date_to')
  if (!custom && !presets.includes(currentQuery.get('period_days') ?? '')) currentQuery.set('period_days', '7')
  const period = currentQuery.toString()
  const revision = useOzon((state) => state.revision)
  const [status, setStatus] = useState<(typeof statusOptions)[number]>(statusOptions[0])
  const catalogPath = ozon + '/catalog?stock=' + status.stock
  const tableQuery = period + '&stock=' + status.stock
  const metricsPath = ozon + '/metrics?' + tableQuery
  const catalog = useResource<{products: Product[]}>('catalog', catalogPath)
  const metrics = useResource<DashboardMetrics>('metrics', metricsPath, revision)
  const comments = useResource<{comments: Comment[]}>('comments', commentsUrl)
  const [query, setQuery] = useState('')
  const [store, setStore] = useState('all')
  const [page, setPage] = useState(1)
  const [size, setSize] = useState(20)
  const [sort, setSort] = useState(defaultSort)
  const [filters, setFilters] = useState<Filters>({})
  const commentState = useComments(!!comments.data, comments.loading)
  const [selectedKey, setSelected] = useState<string | null>(null)
  const tableProducts = metrics.data?.products ?? catalog.data?.products
  const openProduct = useOzon((state) => (state.resources.detail?.data as {product: Product} | undefined)?.product)
  const selected = tableProducts?.find((item) => productKey(item) === selectedKey)
    ?? (openProduct && productKey(openProduct) === selectedKey ? openProduct : undefined)
  const preferenceKey = namespace + '.columns.' + userId
  const [columnPrefs, setColumnPrefs] = useState(() => {
    const saved = readPreference<Partial<Preferences> & {widths?: unknown}>(preferenceKey, {})
    return {...columnSettings(groups, labels, saved), widths: saved.widths}
  })
  const sizing = useColumnSizing(columnPrefs.scale, preferenceKey)
  const visible = visibleGroups(columnPrefs)
  const rows = useMemo(() => {
    const byProduct = new Map(metrics.data?.products.map((product) => [productKey(product), product]))
    const byComment = new Map(comments.data?.comments.map((comment) => [productKey(comment), comment.text]))
    return tableProducts?.map((product) => ({
      product, metrics: byProduct.get(productKey(product)), comment: byComment.get(productKey(product)) ?? '',
    })) ?? []
  }, [tableProducts, metrics.data, comments.data])
  const matching = useMemo(() => matchingRows(rows, query, store, status.value), [rows, query, store, status])
  const loadingRows = !tableProducts && (catalog.loading || metrics.loading) || status.stock === 'working' && !metrics.data && metrics.loading
  const hasMetrics = Boolean(metrics.data)
  const hasComments = Boolean(comments.data)
  const hasProducts = Boolean(tableProducts)
  const available = useCallback((id: number) =>
    hasProducts && (id === 0 || (id === 1 ? hasComments : hasMetrics)), [hasProducts, hasComments, hasMetrics])
  const activeFilters = useMemo(() => Object.fromEntries(Object.entries(filters).filter(([id]) => available(Number(id)))),
    [filters, available])
  const sortId = available(sort.id) ? sort.id : -1
  const filtered = useMemo(() => tableRows(matching, activeFilters, sortId, sort.direction),
    [matching, activeFilters, sortId, sort.direction])
  const summary = useMemo(() => totals(filtered), [filtered])
  useEffect(() => {
    if (!hasMetrics) return
    function shown() {
      const current = useOzon.getState().resources.metrics
      return current?.path === metricsPath ? (current.data as DashboardMetrics | undefined)?.publication : undefined
    }
    return window.OzonReportUpdates.watch(reactDataUrl(ozon + '/table-version?' + tableQuery + '&view=metrics'),
      shown, async (ready, signal) => {
        const next = await request<DashboardMetrics>(metricsPath, {signal, headers: {'X-Ozon-Report-Version': ready.version}})
        if (!next.publication || window.OzonReportUpdates.newer(ready, next.publication)) return
        await refreshAttachedResource('detail', next.publication.version)
        if (!signal.aborted && useOzon.getState().resources.metrics?.path === metricsPath &&
          window.OzonReportUpdates.newer(next.publication, shown())) {
          cancelResource('metrics')
          updateResource<DashboardMetrics>('metrics', () => next)
          await refreshAttachedResource('history', next.publication.version)
        }
      }, { credentials: 'include', onUnauthorized: () => { void useSession.getState().checkSession() } })
  }, [metricsPath, hasMetrics, tableQuery])

  function changePeriod(next: URLSearchParams) {
    setPage(1)
    setFilters({})
    if (next.toString() !== params.toString()) {
      void navigate({ pathname: location.pathname, search: '?' + next.toString(), hash: location.hash })
    }
  }

  function saveColumns(next: Preferences) {
    const updated = {...next, widths: columnPrefs.widths}
    setColumnPrefs(updated)
    savePreference(preferenceKey, updated)
    const ids = new Set(visibleGroups(next).flatMap(group => group.columns.map(column => column.id)))
    if (!ids.has(sort.id) && sort !== defaultSort) {
      setSort(defaultSort)
      setPage(1)
    }
    const kept = Object.entries(filters).filter(([id]) => ids.has(Number(id)))
    if (kept.length !== Object.keys(filters).length) {
      setFilters(Object.fromEntries(kept))
      setPage(1)
    }
  }

  const waitingForMetrics = metrics.loading && !metrics.data
  function tableColumn(column: Column): TableColumn {
    const {id, label, suffix, read} = column
    return {
      id: String(id), label, suffix, kind: kinds[id],
      shortLabel: id === 14 ? 'Сток до' : undefined,
      ...sizing(column.width, id === 1),
      disabled: !available(id),
      initialDirection: read ? -1 : 1,
      total: read ? {cell: summary[id], loading: waitingForMetrics} : undefined,
      filter: {
        values: () => filterValues(matching, activeFilters, id),
        selection: filters[id] ?? null,
        onApply(selection) {
          const next = {...filters}
          if (selection) next[id] = selection
          else delete next[id]
          setFilters(next)
          setPage(1)
        },
      },
    }
  }

  const periodLabel = custom ? [metrics.data?.period_from, metrics.data?.period_to].filter(Boolean).join(' — ')
    : 'за ' + (metrics.data?.period_days ?? currentQuery.get('period_days') ?? 7) + ' дней'
  const failed = [catalog, metrics, comments].flatMap((resource, index) => resource.error
    ? [{error: ['Каталог', 'Показатели', 'Комментарии'][index] + ' · ' + resource.error.message, retry: resource.retry}]
    : [])
  const failure = failed.length ? {
    error: new Error(failed.map(resource => resource.error).join('; ')),
    retry: () => failed.forEach(resource => resource.retry()),
  } : undefined

  return <EconomicsPage label="Юнит-экономика Ozon" className="is-ozon-preview" hasDetail={!!selected}>
    <Toolbar search={query} onSearch={value => { setQuery(value); setPage(1) }}
      store={store} stores={context.stores.filter(item => item.marketplaces.includes('OZON'))} allStores="all"
      onStore={value => { setStore(value); setPage(1) }}
      period={custom ? 'custom' : currentQuery.get('period_days') ?? '7'} query={params}
      applied={metrics.data} loading={metrics.loading} onApply={changePeriod}
      filter={{
        ...ozonProductFilter, title: status.label, value: status.value,
        onChange(option) {
          setStatus(option)
          setPage(1)
          setSelected(null)
        },
      }}
      columns={{ id: 'ozon-column-panel', groups, ...panelOptions(columnPrefs, labels, saveColumns) }} />
    <ProductTable label="Товары Ozon" scale={columnPrefs.scale} tableScale={columnPrefs.tableScale} rows={filtered}
      failure={failure}
      groups={visible.map(group => ({
        key: group.key, nested: group.nested,
        columns: group.columns.map(tableColumn),
        label: group.label + (['actual', 'advertising'].includes(group.key) ? ' ' + periodLabel : ''),
      }))}
      product={({product, metrics: metric}) => ({
        key: productKey(product), title: product.name, article: product.article, store: product.store_name,
        image: product.image_url, barcode: product.barcode, loading: waitingForMetrics,
        rating: metric && format(metric.rating), reviews: metric && format(metric.reviews_count),
        tooltip: metric?.data_issues.map(item => item.detail || reason(item.code)).join('\n'),
        isNew: metric?.is_new, age: metric?.sales_days == null ? 'нет данных' : format(metric.sales_days, ' дн.'),
        ageTitle: metric && byId.get('23')?.read?.(metric).title,
      })}
      comment={commentState}
      read={({metrics: metric}, id) => ({cell: metric && byId.get(id)?.read?.(metric), loading: waitingForMetrics})}
      selectedKey={selectedKey} onOpen={({product}) => setSelected(productKey(product))}
      sort={{id: String(sort.id), direction: sort.direction}} resetSort
      onSort={(id, direction) => {setSort(direction ? {id: Number(id), direction} : defaultSort); setPage(1)}}
      page={page} size={size} onPage={setPage} onSize={setSize} numbered
      loading={loadingRows ? 'Загружаем товары Ozon…' : undefined}
      hideEmpty={!tableProducts || (status.stock === 'working' && !metrics.data)} />
    {selected && <ProductDrawer key={productKey(selected) + ':' + selected.stock_paused} product={selected} period={period} userId={userId}
      onClose={() => setSelected(null)} openProduct={(article) => {
        const key = productKey({store_slug: selected.store_slug, article})
        if (!tableProducts?.some((item) => productKey(item) === key)) {
          setStatus(statusOptions[1])
          setPage(1)
        }
        setSelected(key)
      }} />}
  </EconomicsPage>
}
