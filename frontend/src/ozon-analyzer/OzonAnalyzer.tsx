import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { MouseEvent } from 'react'
import '../../../static/analytics/analyzer.css'
import { AnalyzerDrawer } from './AnalyzerDrawer'
import { AnalyzerTable, ColumnFilter, StoreSummary } from './AnalyzerTable'
import { ForecastSettings } from './ForecastSettings'
import { getAnalyzer, getAnalyzerStores } from './api'
import type { AnalyzerData, AnalyzerNote, AnalyzerRow, AnalyzerStore } from './api'
import { columnLabel, currentMoscowDay, downloadRows, fields, groups, metrics, minWeek, monday, number, shiftDay, weekLabel } from './tableModel'
import type { Column, Group, Segment, TableQuery, Tone } from './tableModel'
import './analyzer.css'

const preferenceKey = 'checkstock.ozon.analyzer.columns.v1'
const todayTurnover = fields.find(column => column.key === 'fact')!.index
const initialColorColumn = fields.find(column => column.key === 'difference')!.index
const emptyRows: AnalyzerRow[] = []
const pageSizes = [20, 50, 100]
const allGroups = groups.map(([group]) => group)
const segments: [Segment, string][] = [['all', 'Все товары'], ['negative', 'В минус'], ['new', 'Новинки']]
const jumps: [Group, string][] = [
  ['product', 'Обзор'], ['traffic', 'Рекламная воронка'], ['performance', 'Эффективность'],
  ['week', 'Заказы по дням'], ['plan', 'Цены и план'], ['turnover', 'Товарооборот'], ['notes', 'Работа по неделе'],
]

interface Preferences {
  dense: boolean
  exact: boolean
  summaryCollapsed: boolean
  visibleGroups: Group[]
  hiddenColumns: string[]
}

interface DataState {
  data: AnalyzerData | null
  target: string
  pending: boolean
  error: string | null
}

interface OpenFilter {
  column: Column
  anchor: HTMLButtonElement
}

function readPreferences(): Preferences {
  const defaults = { dense: false, exact: false, summaryCollapsed: false, visibleGroups: allGroups, hiddenColumns: [] }
  try {
    const saved: Partial<Preferences> | null = JSON.parse(localStorage.getItem(preferenceKey) ?? 'null')
    if (!saved) return defaults
    return {
      dense: !!saved.dense,
      exact: !!saved.exact,
      summaryCollapsed: !!saved.summaryCollapsed,
      visibleGroups: Array.isArray(saved.visibleGroups)
        ? allGroups.filter(group => group === 'product' || saved.visibleGroups!.includes(group)) : allGroups,
      hiddenColumns: Array.isArray(saved.hiddenColumns) ? saved.hiddenColumns : [],
    }
  } catch {
    return defaults
  }
}

function withNote(data: AnalyzerData, note: AnalyzerNote) {
  return {
    ...data,
    rows: data.rows.map(row => {
      if (row.store_slug !== note.store_slug || row.article !== note.article) return row
      const upsert = (notes: AnalyzerNote[]) => {
        const found = notes.some(current => current.id === note.id)
        return found ? notes.map(current => current.id === note.id ? note : current) : [...notes, note]
      }
      return {
        ...row,
        noteHistory: upsert(row.noteHistory),
        notes: data.week.map((day, index) => {
          const notes = row.notes[index] ?? []
          return day === note.action_date ? upsert(notes) : notes
        }),
      }
    }),
  }
}

function useAnalyzer() {
  const [state, setState] = useState<DataState>(() => ({
    data: null, target: monday(currentMoscowDay()), pending: true, error: null,
  }))
  const current = useRef<{ week: string; controller: AbortController } | null>(null)
  const retryRefreshAfter = useRef(0)
  const load = useCallback(async (week: string) => {
    current.current?.controller.abort()
    const controller = new AbortController()
    current.current = { controller, week }
    setState(previous => ({ ...previous, target: week, pending: true, error: null }))
    try {
      const data = await getAnalyzer(week, controller.signal)
      if (!controller.signal.aborted) setState({ data, target: data.week[0], pending: false, error: null })
    } catch (error) {
      if (!controller.signal.aborted) {
        const message = error instanceof Error ? error.message : 'Не удалось загрузить данные.'
        setState(previous => ({ ...previous, pending: false, error: message }))
      }
    } finally {
      if (current.current?.controller === controller) current.current = null
    }
  }, [])

  useEffect(() => {
    let active = true
    queueMicrotask(() => { if (active) void load(monday(currentMoscowDay())) })
    return () => {
      active = false
      current.current?.controller.abort()
    }
  }, [load])

  useEffect(() => {
    if (!state.data || state.pending || state.data.week[0] !== state.target) return
    const validUntil = Date.parse(state.data.coefficient_valid_until)
    if (!Number.isFinite(validUntil)) return

    function refreshExpired() {
      if (document.hidden || Date.now() < Math.max(validUntil, retryRefreshAfter.current)) return
      retryRefreshAfter.current = Date.now() + 60_000
      void load(state.target)
    }

    const wait = Math.min(2_147_483_647, Math.max(100, Math.max(validUntil, retryRefreshAfter.current) - Date.now()))
    const timer = window.setTimeout(refreshExpired, wait)
    document.addEventListener('visibilitychange', refreshExpired)
    return () => {
      window.clearTimeout(timer)
      document.removeEventListener('visibilitychange', refreshExpired)
    }
  }, [load, state.data, state.pending, state.target])

  function applyNote(note: AnalyzerNote) {
    if (current.current) void load(current.current.week)
    setState(previous => previous.data ? { ...previous, data: withNote(previous.data, note) } : previous)
  }

  return { ...state, load, applyNote }
}

function changed<T>(values: T[], value: T, enabled: boolean) {
  return enabled ? [...new Set([...values, value])] : values.filter(candidate => candidate !== value)
}

function ColumnPreferences({ preferences, data, update, close }: {
  preferences: Preferences
  data: AnalyzerData | null
  update: (value: Partial<Preferences>) => void
  close: () => void
}) {
  const firstControl = useRef<HTMLInputElement>(null)
  useEffect(() => { firstControl.current?.focus({ preventScroll: true }) }, [])

  return (
    <div className="column-panel analyzer-preferences" role="dialog" aria-label="Вид таблицы">
      <strong>Вид таблицы</strong>
      <label><input type="checkbox" ref={firstControl} checked={preferences.exact}
        onChange={event => update({ exact: event.currentTarget.checked })} />Отдельные столбцы товара</label>
      <label><input type="checkbox" checked={preferences.dense}
        onChange={event => update({ dense: event.currentTarget.checked })} />Компактные строки</label>
      {groups.map(([group, label]) => (
        <fieldset key={group} className="analyzer-preference-group">
          <label><input type="checkbox" checked={preferences.visibleGroups.includes(group)} disabled={group === 'product'}
            onChange={event => update({ visibleGroups: changed(preferences.visibleGroups, group, event.currentTarget.checked) })} />{label}</label>
          <div className="analyzer-preference-columns">
            {fields.filter(column => column.group === group && column.key !== 'name').map(column => {
              const id = metrics.columnId(column)
              const checked = !preferences.hiddenColumns.includes(id)
              return <label key={id}><input type="checkbox" checked={checked}
                onChange={event => update({ hiddenColumns: changed(preferences.hiddenColumns, id, !event.currentTarget.checked) })} />
                {columnLabel(column, data ?? undefined)}</label>
            })}
          </div>
        </fieldset>
      ))}
      <div className="panel-actions">
        <button type="button" className="button" onClick={() => update({ visibleGroups: allGroups, hiddenColumns: [] })}>Показать все</button>
        <button type="button" className="button primary" onClick={close}>Готово</button>
      </div>
    </div>
  )
}

export function OzonAnalyzer() {
  const { data, target, pending, error, load, applyNote } = useAnalyzer()
  const [preferences, setPreferences] = useState(readPreferences)
  const [query, setQuery] = useState<TableQuery>({
    query: '', segment: 'all', color: 'all', colorColumn: initialColorColumn, filters: {}, sort: todayTurnover, direction: -1,
  })
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(20)
  const [jump, setJump] = useState<Group>('product')
  const [columnsOpen, setColumnsOpen] = useState(false)
  const [filter, setFilter] = useState<OpenFilter | null>(null)
  const [selection, setSelection] = useState<{ id: string; day: string | null } | null>(null)
  const [settingsOpen, setSettingsOpen] = useState(false)
  const [configuredStores, setConfiguredStores] = useState<AnalyzerStore[] | null>(null)
  const scroll = useRef<HTMLDivElement>(null)
  const columnsTrigger = useRef<HTMLButtonElement>(null)
  const selectionTrigger = useRef<HTMLElement | null>(null)

  const rows = data?.rows ?? emptyRows
  const columns = useMemo(() => metrics.displayColumns(
    new Set(preferences.visibleGroups), preferences.exact, 160, new Set(preferences.hiddenColumns),
  ), [preferences.exact, preferences.hiddenColumns, preferences.visibleGroups])
  const availableColors = columns.filter(column => ['roi', 'difference', 'deviation', 'day'].includes(column.type))
  const colorColumn = availableColors.some(column => column.index === query.colorColumn)
    ? query.colorColumn : availableColors[0]?.index
  const displayedWeek = data?.week[0] ?? target
  const currentWeek = monday(data?.today ?? currentMoscowDay())
  const filtered = useMemo(() => metrics.tableRows(rows, query), [rows, query])
  const filterCandidates = useMemo(() => metrics.filter(rows, query), [rows, query])
  const pages = Math.max(1, Math.ceil(filtered.length / pageSize))
  const activePage = Math.min(page, pages)
  const start = (activePage - 1) * pageSize
  const selectionRow = selection ? rows.find(row => row.id === selection.id) : undefined
  const stores = configuredStores ?? [...new Map(rows.map(row => [row.store_slug, { slug: row.store_slug, name: row.project }])).values()]

  useEffect(() => {
    document.title = 'РАКЕТА — Анализатор товаров Ozon'
    const controller = new AbortController()
    void getAnalyzerStores(controller.signal).then(result => setConfiguredStores(result)).catch(() => undefined)
    return () => controller.abort()
  }, [])

  useEffect(() => {
    try { localStorage.setItem(preferenceKey, JSON.stringify(preferences)) } catch { }
  }, [preferences])

  useEffect(() => {
    if (!filter && !columnsOpen) return
    function dismiss(event: Event) {
      if (event instanceof KeyboardEvent && event.key !== 'Escape') return
      if (event instanceof PointerEvent && event.target instanceof Element
        && event.target.closest('.analyzer-filter-popover, .tf-btn, .columns-wrap')) return
      if (event instanceof KeyboardEvent) (filter?.anchor ?? columnsTrigger.current)?.focus()
      setFilter(null)
      setColumnsOpen(false)
    }
    document.addEventListener('keydown', dismiss)
    document.addEventListener('pointerdown', dismiss)
    return () => {
      document.removeEventListener('keydown', dismiss)
      document.removeEventListener('pointerdown', dismiss)
    }
  }, [filter, columnsOpen])

  function updateQuery(update: Partial<TableQuery>) {
    setQuery(previous => ({ ...previous, ...update }))
    setPage(1)
  }

  function updatePreferences(update: Partial<Preferences>) {
    const next = { ...preferences, ...update }
    setPreferences(next)
    if (!update.hiddenColumns && !update.visibleGroups && update.exact === undefined) return
    const active = new Set(metrics.displayColumns(new Set(next.visibleGroups), next.exact, 160,
      new Set(next.hiddenColumns)).map(column => column.index))
    const filters = Object.fromEntries(Object.entries(query.filters).filter(([index]) => active.has(Number(index))))
    updateQuery({ filters, color: active.has(query.colorColumn) ? query.color : 'all' })
  }

  function selectWeek(offset: number) {
    const next = shiftDay(target, offset)
    if (next < minWeek || next > currentWeek) return
    setSelection(null)
    setFilter(null)
    updateQuery({ filters: {} })
    void load(next)
  }

  function openRow(row: AnalyzerRow, day: string | null) {
    selectionTrigger.current = document.activeElement instanceof HTMLElement ? document.activeElement : null
    setSelection({ id: row.id, day })
  }

  function closeRow() {
    setSelection(null)
    selectionTrigger.current?.focus()
  }

  function openFilter(column: Column, event: MouseEvent<HTMLButtonElement>) {
    setColumnsOpen(false)
    setFilter(filter?.column.index === column.index ? null : { column, anchor: event.currentTarget })
  }

  function closeFilter() {
    filter?.anchor.focus()
    setFilter(null)
  }

  function applyFilter(values: Set<string> | null) {
    if (!filter) return
    const filters = { ...query.filters }
    if (values) filters[filter.column.index] = values
    else delete filters[filter.column.index]
    updateQuery({ filters })
    closeFilter()
  }

  function jumpTo(group: Group) {
    const container = scroll.current
    if (!container) return
    if (group === 'product') {
      container.scrollLeft = 0
    } else {
      const target = container.querySelector('[data-column-group="' + group + '"]')
      if (!target) return
      const pinned = columns.reduce((width, column) => width + (column.frozenLeft == null ? 0 : column.width), 0)
      container.scrollLeft += target.getBoundingClientRect().left - container.getBoundingClientRect().left - pinned
    }
    setJump(group)
  }

  const empty = pending ? null : (
    <div className="empty">
      <strong>Товары не найдены</strong>
      <span>Попробуйте другой запрос или сбросьте фильтры.</span>
      <button className="button" type="button" onClick={() => updateQuery({ query: '', segment: 'all', color: 'all', filters: {} })}>
        Сбросить фильтры
      </button>
    </div>
  )

  return (
    <section id="analyzer" className={'analyzer ozon-analyzer' + (preferences.dense ? ' compact' : '')} aria-label="Анализатор Ozon">
      <div className="analyzer-main">
        <section className="toolbar" aria-label="Фильтры товаров">
          <div className="report-search">
            <div className="heading-left">
              <h1>Анализатор товаров</h1><span className="demo">Ozon</span>
              <button type="button" className="button" disabled={!stores.length} onClick={() => setSettingsOpen(true)}>
                Коэффициенты D
              </button>
            </div>
            <div className="search-row">
              <label className="search analyzer-search">
                <input type="search" aria-label="Поиск товаров" placeholder="Название, артикул или баркод"
                  value={query.query} onChange={event => updateQuery({ query: event.currentTarget.value })} />
              </label>
              <div className="segments" aria-label="Состояние товара">
                {segments.map(([key, label]) => (
                  <button type="button" key={key} className={query.segment === key ? 'active' : undefined}
                    aria-pressed={query.segment === key} onClick={() => updateQuery({ segment: key })}>{label}</button>
                ))}
              </div>
              <div className="color-filters">
                <label>Цвет в столбце <select aria-label="Столбец для фильтра по цвету" disabled={colorColumn == null}
                  value={colorColumn ?? ''} onChange={event => updateQuery({ colorColumn: Number(event.currentTarget.value) })}>
                  {availableColors.map(column => <option key={column.index} value={column.index}>{columnLabel(column, data ?? undefined)}</option>)}
                </select></label>
                <select aria-label="Фильтр по цвету" value={query.color} disabled={colorColumn == null}
                  onChange={event => updateQuery({ color: event.currentTarget.value as Tone, colorColumn: colorColumn ?? initialColorColumn })}>
                  <option value="all">Все цвета</option><option value="red">Красный · ниже цели / в минус</option>
                  <option value="green">Зелёный · выше цели / в плюс</option><option value="neutral">Без отклонения</option>
                  <option value="empty">Нет данных</option>
                </select>
              </div>
            </div>
          </div>
          <StoreSummary ready={Boolean(data)} loading={pending} rows={filtered} collapsed={preferences.summaryCollapsed}
            onToggle={() => updatePreferences({ summaryCollapsed: !preferences.summaryCollapsed })} />
        </section>
        {pending && <div className="load-status" role="status">Загрузка данных за {weekLabel(target)}…</div>}
        {error && <div className="load-status" role="alert">
          {error} {data && 'На экране осталась ранее загруженная неделя.'}
          <button type="button" className="button" onClick={() => void load(target)}>Повторить</button>
        </div>}
        <div className="table-workspace">
          <section className="table-card" aria-label="Таблица товаров Ozon">
            <div className="table-top">
              <div className="table-navigation">
                <div className="table-title">Товары <span>{number(filtered.length)}</span></div>
                <div className="jumps" aria-label="Перейти к блоку">
                  {jumps.filter(([group]) => columns.some(column => column.group === group)).map(([group, label]) => (
                    <button type="button" key={group} className={group === jump ? 'active' : undefined}
                      disabled={!data} onClick={() => jumpTo(group)}>{label}</button>
                  ))}
                </div>
              </div>
              <div className="table-actions">
                <div className="period">
                  <button type="button" aria-label="Предыдущая неделя" disabled={target <= minWeek} onClick={() => selectWeek(-7)}>‹</button>
                  <div className="period-text">
                    <small>{displayedWeek === currentWeek ? 'Текущая неделя' : 'Выбранная неделя'}</small>
                    <strong>{weekLabel(displayedWeek)}</strong>
                  </div>
                  <button type="button" aria-label="Следующая неделя" disabled={target >= currentWeek} onClick={() => selectWeek(7)}>›</button>
                </div>
                <button type="button" className="button" disabled={pending || !data || !filtered.length}
                  onClick={() => { if (data) downloadRows(filtered, data) }}>Экспорт</button>
                <div className="columns-wrap">
                  <button type="button" className="button" ref={columnsTrigger} aria-expanded={columnsOpen}
                    onClick={() => { setColumnsOpen(!columnsOpen); setFilter(null) }}>Колонки</button>
                  {columnsOpen && <ColumnPreferences preferences={preferences} data={data} update={updatePreferences}
                    close={() => { setColumnsOpen(false); columnsTrigger.current?.focus() }} />}
                </div>
              </div>
            </div>
            {data
              ? <AnalyzerTable data={data} columns={columns} filtered={filtered}
                  visible={filtered.slice(start, start + pageSize)} busy={pending} scroll={scroll}
                  selectedId={selectionRow?.id} filters={query.filters} activeFilter={filter?.column.index}
                  sort={query.sort} direction={query.direction} onRow={openRow} onFilter={openFilter} empty={empty} />
              : <div className="scroll" aria-busy={pending} />}
            <footer className="table-footer">
              <span>{filtered.length ? 'Показано ' + (start + 1) + '–' + Math.min(start + pageSize, filtered.length)
                + ' из ' + filtered.length + ' товаров' : data ? 'Показано 0 товаров' : '—'}</span>
              <div className="footer-right">
                <label htmlFor="ozon-analyzer-page-size">На странице</label>
                <select id="ozon-analyzer-page-size" aria-label="Товаров на странице" value={pageSize}
                  onChange={event => { setPageSize(Number(event.currentTarget.value)); setPage(1) }}>
                  {pageSizes.map(size => <option key={size}>{size}</option>)}
                </select>
                <button type="button" className="icon-button" disabled={pending || activePage === 1}
                  aria-label="Предыдущая страница" onClick={() => setPage(activePage - 1)}>‹</button>
                <span className="page-num">{activePage + ' / ' + pages}</span>
                <button type="button" className="icon-button" disabled={pending || activePage === pages}
                  aria-label="Следующая страница" onClick={() => setPage(activePage + 1)}>›</button>
              </div>
            </footer>
          </section>
          {data && selection && selectionRow && <AnalyzerDrawer key={selectionRow.id}
            row={selectionRow} data={data} day={selection.day} close={closeRow} onNoteSaved={applyNote} />}
        </div>
      </div>
      {data && filter && <ColumnFilter key={filter.column.index} column={filter.column}
        label={columnLabel(filter.column, data)} rows={filterCandidates} selected={query.filters[filter.column.index]}
        anchor={filter.anchor} apply={applyFilter} close={closeFilter} sort={direction => {
          updateQuery({ sort: filter.column.index, direction })
          closeFilter()
        }} />}
      {settingsOpen && <ForecastSettings stores={stores} close={() => setSettingsOpen(false)}
        onSaved={() => { if (data) void load(data.week[0]) }} />}
    </section>
  )
}
