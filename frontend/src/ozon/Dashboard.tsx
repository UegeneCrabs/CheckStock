import { useEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import type { FormEvent } from 'react'
import { useSearchParams } from 'react-router'
import { useSession } from '../auth/session'
import { commentsUrl, ozon, productKey, request, write } from './api'
import type { Comment, Context, DashboardMetrics, Product, ReportPublication } from './api'
import { cancelResource, refreshAttachedResource, updateResource, useOzon, useResource } from './store'
import { groups, matchingRows, tableRows, totals } from './table'
import type { Cell, Column } from './table'
import { Copy, Failure, Photo, Shimmer } from './ui'
import { format, readPreference, reason, savePreference } from './format'
import { ProductDrawer } from './ProductDrawer'
import { CommentFilter } from './CommentFilter'

const periods = ['7', '14', '30']
const statusOptions = [
  {value: 'in_stock', label: 'С остатками', stock: 'in_stock'},
  {value: 'all', label: 'Все', stock: 'all'},
  {value: 'out_of_stock', label: 'Без остатков', stock: 'out_of_stock'},
  {value: 'incomplete', label: 'С неполными данными для расчёта юнитки', stock: 'working'},
  {value: 'new', label: 'Новинки', stock: 'working'},
  {value: 'negative', label: 'Товары в минус', stock: 'working'},
] as const
const namespace = 'checkstock.unit-economics-ozon'
const groupOrder = groups.map((group) => group.key)
interface Preferences { order: string[]; hidden: string[]; widths: Record<number, number> }
declare global {
  interface Window {
    OzonReportUpdates: {
      watch(url: string, shown: () => ReportPublication | undefined, apply: (ready: ReportPublication, signal: AbortSignal) => Promise<void>): () => void
      newer(next?: ReportPublication, current?: ReportPublication): boolean
    }
    OzonTableLayout: {
      anchorFilter(button: HTMLButtonElement, menu: HTMLElement, close: () => void): () => void
      resizedColumnUnits(heading: HTMLTableCellElement, totalUnits: number, pixels: number): number
    }
  }
}
const defaultPreferences: Preferences = {order: groupOrder, hidden: [], widths: {}}

function preferences(key: string): Preferences {
  const saved = readPreference(key, defaultPreferences)
  return {
    order: [...new Set(['product', ...Array.isArray(saved.order) ? saved.order.filter((entry) => groupOrder.includes(entry)) : [], ...groupOrder])],
    hidden: Array.isArray(saved.hidden) ? saved.hidden : [],
    widths: saved.widths ?? {},
  }
}

function CommentField({product, text}: {product: Product; text: string}) {
  const [draft, setDraft] = useState<string | null>(null)
  const [status, setStatus] = useState<{pending: boolean; error?: Error}>({pending: false})
  async function save() {
    if (status.pending || draft == null || draft === text) return
    setStatus({pending: true})
    const session = useSession.getState().session
    try {
      const comment = await write<Comment>(commentsUrl, {store_slug: product.store_slug, article: product.article, text: draft}, 'PUT')
      const current = useSession.getState().session
      if (session.status === 'authenticated' && current.status === 'authenticated' && session.profile.id === current.profile.id) {
        cancelResource('comments')
        updateResource<{comments: Comment[]}>('comments', (data) => ({
          comments: [...data.comments.filter((item) => productKey(item) !== productKey(comment)), comment],
        }))
      }
      setDraft(null)
      setStatus({pending: false})
    } catch (error) {
      setStatus({pending: false, error: error as Error})
    }
  }
  return <>
    <textarea className="ue1c-comment-input" maxLength={480} disabled={status.pending}
      aria-label={'Комментарий к товару ' + product.name} placeholder="Добавить комментарий..."
      value={draft ?? text} onChange={(event) => setDraft(event.target.value)} onBlur={() => void save()} />
    {status.pending && <Shimmer label="Сохраняем комментарий" />}
    {status.error && <Failure error={status.error} retry={() => void save()} />}
  </>
}

function Value({cell, suffix}: {cell?: Cell; suffix?: string}) {
  return <strong className={cell?.partial ? 'ue1c-coverage-value is-partial' : undefined}
    title={cell?.title}>
    {cell?.prefix}{format(cell?.value, suffix).replace(/[\u00a0\u202f](?=\d)/g, ' ')}
    {cell?.partial && cell.value != null && <small className="ozon-partial" aria-label="Неполные данные"> *</small>}
  </strong>
}

export function Dashboard({context, userId}: {context: Context; userId: number}) {
  const [params, setParams] = useSearchParams()
  const currentQuery = new URLSearchParams()
  for (const field of ['period_days', 'date_from', 'date_to']) {
    const value = params.get(field)
    if (value) currentQuery.set(field, value)
  }
  const custom = currentQuery.has('date_from') || currentQuery.has('date_to')
  if (!custom && !periods.includes(currentQuery.get('period_days') ?? '')) currentQuery.set('period_days', '7')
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
  const [sort, setSort] = useState({id: 4, direction: -1})
  const [filters, setFilters] = useState<Record<number, string>>({})
  const [commentFilter, setCommentFilter] = useState<ReadonlySet<string> | null>(null)
  const [filterColumn, setFilterColumn] = useState<number | null>(null)
  const [dateForm, setDateForm] = useState<{period: string; from: string; to: string} | null>(null)
  const [selectedKey, setSelected] = useState<string | null>(null)
  const tableProducts = metrics.data?.products ?? catalog.data?.products
  const openProduct = useOzon((state) => (state.resources.detail?.data as {product: Product} | undefined)?.product)
  const selected = tableProducts?.find((item) => productKey(item) === selectedKey)
    ?? (openProduct && productKey(openProduct) === selectedKey ? openProduct : undefined)
  const [showColumns, setShowColumns] = useState(false)
  const resizeStart = useRef(0)
  const preferenceKey = namespace + '.columns.' + userId
  const [columnPrefs, setColumnPrefs] = useState(() => preferences(preferenceKey))
  const visible = columnPrefs.order.filter((key) => key === 'product' || !columnPrefs.hidden.includes(key))
    .flatMap((key) => groups.filter((group) => group.key === key))
  const visibleColumns = visible.flatMap((group) => group.columns.map((column) => ({...column, groupKey: group.key})))
  const tableUnits = visibleColumns.reduce((sum, column) => sum + (columnPrefs.widths[column.id] ?? column.width), 0)
  const minTableWidth = `calc(var(--ozon-column-unit, 1px) * ${tableUnits})`
  const rows = useMemo(() => {
    const byProduct = new Map(metrics.data?.products.map((product) => [productKey(product), product]))
    const byComment = new Map(comments.data?.comments.map((comment) => [productKey(comment), comment.text]))
    return tableProducts?.map((product) => ({
      product, metrics: byProduct.get(productKey(product)), comment: byComment.get(productKey(product)) ?? '',
    })) ?? []
  }, [tableProducts, metrics.data, comments.data])
  const matching = useMemo(() => matchingRows(rows, query, store, status.value), [rows, query, store, status])
  const loadingRows = !tableProducts && (catalog.loading || metrics.loading) || status.stock === 'working' && !metrics.data && metrics.loading
  const commentChoices = useMemo(() => [...new Set(matching.map((row) => row.comment))]
    .sort((a, b) => a.localeCompare(b, 'ru')), [matching])
  const filtered = useMemo(() => tableRows(matching, metrics.data ? filters : {}, commentFilter,
    metrics.data || sort.id <= 1 ? sort.id : -1, sort.direction), [matching, filters, commentFilter, sort, metrics.data])
  const summary = useMemo(() => totals(filtered), [filtered])
  const pageCount = Math.max(1, Math.ceil(filtered.length / size))
  const currentPage = Math.min(page, pageCount)
  const items = filtered.slice((currentPage - 1) * size, currentPage * size)
  const dates = dateForm?.period === period ? dateForm : {
    period, from: params.get('date_from') ?? metrics.data?.period_from ?? '', to: params.get('date_to') ?? metrics.data?.period_to ?? '',
  }
  const selection = dateForm?.period === period || custom ? 'custom' : currentQuery.get('period_days') ?? '7'

  const publication = metrics.data?.publication
  const publishedAt = publication ? new Date(publication.published_at) : null
  const hasMetrics = Boolean(metrics.data)
  const [publicationHeader, setPublicationHeader] = useState<HTMLElement | null>(null)
  useEffect(() => {
    const laptop = window.matchMedia('(min-width: 761px) and (max-width: 1600px)')
    const placePublication = () => setPublicationHeader(laptop.matches ? document.getElementById('app-header') : null)
    placePublication()
    laptop.addEventListener('change', placePublication)
    return () => laptop.removeEventListener('change', placePublication)
  }, [])
  useEffect(() => {
    if (!hasMetrics) return
    function shown() {
      const current = useOzon.getState().resources.metrics
      return current?.path === metricsPath ? (current.data as DashboardMetrics | undefined)?.publication : undefined
    }
    return window.OzonReportUpdates.watch('/static/checkstock-ui' + ozon + '/table-version?' + tableQuery + '&view=metrics',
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
      })
  }, [metricsPath, hasMetrics, tableQuery])

  function changePeriod(values: Record<string, string>) {
    const next = new URLSearchParams(params)
    for (const field of ['period_days', 'date_from', 'date_to']) next.delete(field)
    for (const [key, value] of Object.entries(values)) next.set(key, value)
    setDateForm(null)
    setPage(1)
    setFilters({})
    setCommentFilter(null)
    setParams(next)
  }

  function applyDates(event: FormEvent) {
    event.preventDefault()
    changePeriod({date_from: dates.from, date_to: dates.to})
  }

  function saveColumns(next: Preferences) {
    setColumnPrefs(next)
    savePreference(preferenceKey, next)
  }

  function move(key: string, step: number) {
    const order = [...columnPrefs.order]
    const index = order.indexOf(key)
    if (index + step < 1 || index + step >= order.length) return
    order.splice(index, 1)
    order.splice(index + step, 0, key)
    saveColumns({...columnPrefs, order})
  }

  function resize(id: number, value: number) {
    const width = Math.max(55, Math.min(600, Math.round(value)))
    saveColumns({...columnPrefs, widths: {...columnPrefs.widths, [id]: width}})
  }

  function columnHeading(column: Column, groupKey?: string) {
    function resizeBy(handle: HTMLButtonElement, pixels: number) {
      const heading = handle.closest('th')
      if (heading) resize(column.id, window.OzonTableLayout.resizedColumnUnits(heading, tableUnits, heading.getBoundingClientRect().width + pixels))
    }
    const enabled = column.id === 0 || (column.id === 1 ? !!comments.data : !!metrics.data)
    return <th key={column.id} scope="col" rowSpan={groupKey ? 2 : undefined} data-column-group={groupKey} aria-sort={sort.id === column.id ? sort.direction === 1 ? 'ascending' : 'descending' : undefined}>
      <button type="button" disabled={!enabled} className="ozon-sort" onClick={() => setSort({id: column.id, direction: sort.id === column.id ? -sort.direction : column.read ? -1 : 1})}>
        {column.label}{sort.id === column.id && enabled && (sort.direction === 1 ? ' ↑' : ' ↓')}
      </button>
      {column.id === 1
        ? <CommentFilter values={commentChoices} selection={commentFilter} disabled={!enabled}
          onApply={(selection) => {setCommentFilter(selection); setPage(1)}}
          onSort={(direction) => {setSort({id: column.id, direction}); setPage(1)}} />
        : <button type="button" className="ozon-filter" title={'Фильтр · ' + column.label}
          disabled={!enabled} onClick={() => setFilterColumn(filterColumn === column.id ? null : column.id)}>⌕</button>}
      {filterColumn === column.id && enabled && <input className="ozon-filter-input" type="search" aria-label={'Фильтр · ' + column.label}
        value={filters[column.id] ?? ''} onChange={(event) => {setFilters({...filters, [column.id]: event.target.value}); setPage(1)}} />}
      <button type="button" className="ue1c-column-resize" aria-label={'Изменить ширину · ' + column.label}
        onKeyDown={(event) => {
          if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
            event.preventDefault(); resizeBy(event.currentTarget, event.key === 'ArrowLeft' ? -10 : 10)
          }
        }}
        onPointerDown={(event) => {event.currentTarget.setPointerCapture(event.pointerId); resizeStart.current = event.clientX}}
        onPointerUp={(event) => resizeBy(event.currentTarget, event.clientX - resizeStart.current)} />
    </th>
  }

  const periodLabel = custom ? [metrics.data?.period_from, metrics.data?.period_to].filter(Boolean).join(' — ')
    : 'за ' + (metrics.data?.period_days ?? currentQuery.get('period_days') ?? 7) + ' дней'

  const publicationNotice = publication && publishedAt && <div className="ue1c-report-publication">
    <time dateTime={publication.published_at}>Таблица сформирована {publishedAt.toLocaleDateString('ru-RU', {
      timeZone: 'Europe/Moscow',
    })} в {publishedAt.toLocaleTimeString('ru-RU', {
      timeZone: 'Europe/Moscow', hour: '2-digit', minute: '2-digit',
    })} МСК</time>
  </div>

  return <section className={'ue1c-page is-ozon-preview has-totals' + (selected ? ' has-detail' : '')}
    aria-label="Юнит-экономика Ozon">
    <div className="ue1c-toolbar">
      <label className="ue1c-field ue1c-search-field"><span aria-hidden="true">⌕</span>
        <input type="search" placeholder="Поиск по всем столбцам" aria-label="Поиск по всем столбцам таблицы"
          value={query} onChange={(event) => {setQuery(event.target.value); setPage(1)}} />
      </label>
      <select className="ue1c-select" aria-label="Магазин" value={store}
        onChange={(event) => {setStore(event.target.value); setPage(1)}}>
        <option value="all">Все магазины</option>
        {context.stores.filter((item) => item.marketplaces.includes('OZON')).map((item) => <option key={item.slug} value={item.slug}>{item.name}</option>)}
      </select>
      <select className="ue1c-select ue1c-ozon-product-filter" aria-label="Фильтр товаров"
        title={status.label} value={status.value}
        onChange={(event) => {
          const option = statusOptions.find((item) => item.value === event.target.value)
          if (option) {setStatus(option); setPage(1); setSelected(null)}
        }}>
        {statusOptions.map(({value, label}) => <option key={value} value={value}>{label}</option>)}
      </select>
      <label className="ue1c-period-select"><span>Период</span>
        <select className="ue1c-select" value={selection} onChange={(event) => {
          const next = event.target.value
          if (next === 'custom') setDateForm(dates)
          else changePeriod({period_days: next})
        }}>
          {periods.map((value) => <option key={value} value={value}>{value} дней</option>)}
          <option value="custom">Свои даты</option>
        </select>
      </label>
      <form className="ue1c-period-range" onSubmit={applyDates}>
        <label><span>С</span><input type="date" required value={dates.from} aria-label="Начало периода"
          max={dates.to || metrics.data?.last_complete_day} onChange={(event) => setDateForm({...dates, from: event.target.value})} /></label>
        <span className="ue1c-period-separator" aria-hidden="true">—</span>
        <label><span>По</span><input type="date" required value={dates.to} aria-label="Конец периода"
          min={dates.from} max={metrics.data?.last_complete_day} onChange={(event) => setDateForm({...dates, to: event.target.value})} /></label>
        <button className="ue1c-period-apply" disabled={!dates.from || !dates.to}>Применить</button>
      </form>
      <div className="ue1c-column-settings">
        <button className="ue1c-ghost-button" type="button" aria-expanded={showColumns} onClick={() => setShowColumns(!showColumns)}>Колонки</button>
        {showColumns && <div className="ue1c-column-panel"><strong>Порядок и видимость</strong>
          {columnPrefs.order.filter((key) => key !== 'product').map((key, index) =>
            <div className="ue1c-column-option" key={key} draggable
              onDragStart={(event) => event.dataTransfer.setData('text/plain', key)}
              onDragOver={(event) => event.preventDefault()}
              onDrop={(event) => {
                event.preventDefault()
                const dragged = event.dataTransfer.getData('text/plain')
                const source = columnPrefs.order.indexOf(dragged)
                if (source > 0) move(dragged, index + 1 - source)
              }}>
              <span className="ue1c-column-grip" aria-hidden="true">⋮⋮</span>
              <label><input type="checkbox" checked={!columnPrefs.hidden.includes(key)} onChange={(event) => saveColumns({
                ...columnPrefs, hidden: event.target.checked ? columnPrefs.hidden.filter((item) => item !== key) : [...columnPrefs.hidden, key],
              })} /> {groups.find((group) => group.key === key)?.label}</label>
              <div><button type="button" aria-label="Выше" onClick={() => move(key, -1)}>↑</button>
                <button type="button" aria-label="Ниже" onClick={() => move(key, 1)}>↓</button></div>
            </div>)}
        </div>}
      </div>
      {publicationHeader && publicationNotice ? createPortal(publicationNotice, publicationHeader) : publicationNotice}
    </div>
    {[catalog, metrics, comments].map((resource, index) => resource.error && (index !== 0 || !metrics.data) &&
      <Failure key={index} error={new Error(['Каталог', 'Показатели', 'Комментарии'][index] + ' · ' + resource.error.message)} retry={resource.retry} />)}
    <section className="ue1c-table-card" aria-label="Таблица товаров">
      <div className="ue1c-table-wrap">
        <table className="data-table ue1c-redesign-table" style={{minWidth: minTableWidth}}>
          <colgroup>{visible.flatMap((group) => group.columns.map((column) => <col key={column.id} data-column-group={group.key}
            style={{width: `calc(var(--ozon-column-unit, 1px) * ${columnPrefs.widths[column.id] ?? column.width})`}} />))}</colgroup>
          <thead>
            <tr className="ue1c-group-row">{visible.map((group) => group.columns.length === 1
              ? columnHeading(group.columns[0], group.key)
              : <th key={group.key} colSpan={group.columns.length} data-column-group={group.key} className="ue1c-header-group ue1c-group-start">
              {group.label}{['actual', 'advertising'].includes(group.key) && ' ' + periodLabel}
            </th>)}</tr>
            <tr className="ue1c-subhead-row">{visible.filter((group) => group.columns.length > 1)
              .flatMap((group) => group.columns.map((column) => columnHeading(column)))}</tr>
            <tr className="ue1c-totals-row">{visibleColumns.map((column) => <th key={column.id} data-column-group={column.groupKey}
              title="Все товары по текущим фильтрам, включая другие страницы.">
              {column.id === 0 ? 'Итого · ' + filtered.length : column.read && (metrics.loading && !metrics.data
                ? <Shimmer label="Загружаем итоги" /> : <Value cell={summary[column.id]} suffix={column.suffix} />)}
            </th>)}</tr>
          </thead>
          <tbody>
            {loadingRows && Array.from({length: 8}, (_, row) => <tr key={row} aria-hidden={row > 0}>{visibleColumns.map((column) =>
              <td key={column.id}><Shimmer label="Загружаем товары" /></td>)}</tr>)}
            {items.map(({product, metrics: metric, comment}) => <tr key={productKey(product)}
              className={selected?.id === product.id ? 'is-selected' : undefined}>
              {visibleColumns.map((column) => {
                if (column.id === 0) {
                  const facts = metric ? `${product.store_name} ★ ${format(metric.rating)} ${format(metric.reviews_count)} отзывов` : product.store_name
                  return <td key={column.id}><div className="ue1c-product">
                    <Photo src={product.image_url} name={product.name} className="ue1c-product-thumb" />
                    <div><button className="ue1c-product-name" type="button" onClick={() => setSelected(productKey(product))}
                      title={metric?.data_issues.map((item) => item.detail || reason(item.code)).join('\n') || undefined}>{product.name}</button>
                      <div className="ue1c-product-meta">
                        <span className="ue1c-product-ids"><Copy text={product.article} label="Скопировать артикул" prefix="Арт." />
                          {product.barcode && <Copy text={product.barcode} label="Скопировать баркод" prefix="Баркод" />}</span>
                        <span className="ue1c-product-facts" title={facts}>{facts}</span>
                      </div>
                    </div>
                  </div></td>
                }
                if (column.id === 1) return <td key={column.id} className="ue1c-col-comments">{comments.data
                  ? <CommentField product={product} text={comment} /> : comments.loading ? <Shimmer label="Загружаем комментарий" /> : '—'}</td>
                const cell = metric && column.read?.(metric)
                if (column.id === 23) return <td key={column.id} className="ue1c-newness">
                  {metrics.loading && !metrics.data ? <Shimmer label="Загружаем показатель" /> : <>
                    <span className={'ue1c-new-badge' + (metric?.is_new ? ' is-new' : '')} title={cell?.title}>{format(cell?.value)}</span>
                    <small>{metric?.sales_days == null ? 'нет данных' : format(metric.sales_days, ' дн.')}</small>
                  </>}
                </td>
                return <td key={column.id} data-column-group={column.groupKey} data-value-column={column.id} className={'ue1c-num' + (cell?.partial ? ' ue1c-partial-cell' : '') + ([2, 3, 5, 6].includes(column.id) && Number(cell?.value) < 0 ? ' ue1c-roi-negative' : '')}>
                  {metrics.loading && !metrics.data ? <Shimmer label="Загружаем показатель" /> : <Value cell={cell} suffix={column.suffix} />}
                </td>
              })}
            </tr>)}
          </tbody>
        </table>
        {tableProducts && !loadingRows && !items.length && <div className="ue1c-empty">Ничего не найдено. Измените поиск или фильтр.</div>}
      </div>
      <footer className="ue1c-table-footer"><span>Показано {items.length ? (currentPage - 1) * size + 1 + '–' + ((currentPage - 1) * size + items.length) : '0'} из {filtered.length} товаров</span>
        <div className="ue1c-footer-actions">
          <label className="ue1c-page-size">На странице <select value={size} onChange={(event) => {setSize(Number(event.target.value)); setPage(1)}}>
            {[20, 50, 100].map((value) => <option key={value}>{value}</option>)}
          </select></label>
          <nav className="ue1c-pagination" aria-label="Страницы">
            <button type="button" className="ue1c-page-button" aria-label="Предыдущая страница" disabled={currentPage <= 1} onClick={() => setPage(currentPage - 1)}>‹</button>
            {[...new Set([1, currentPage - 1, currentPage, currentPage + 1, pageCount])].filter((value) => value > 0 && value <= pageCount).sort((a, b) => a - b).map((value) =>
              <button type="button" key={value} className={'ue1c-page-button' + (value === currentPage ? ' is-current' : '')}
                aria-current={value === currentPage ? 'page' : undefined} onClick={() => setPage(value)}>{value}</button>)}
            <button type="button" className="ue1c-page-button" aria-label="Следующая страница" disabled={currentPage >= pageCount} onClick={() => setPage(currentPage + 1)}>›</button>
          </nav>
        </div>
      </footer>
    </section>
    {selected && <ProductDrawer key={productKey(selected) + ':' + selected.stock_paused} product={selected} period={period} userId={userId}
      onClose={() => setSelected(null)} openProduct={(article) => {
        const key = productKey({store_slug: selected.store_slug, article})
        if (!tableProducts?.some((item) => productKey(item) === key)) {
          setStatus(statusOptions[1])
          setPage(1)
        }
        setSelected(key)
      }} />}
  </section>
}
