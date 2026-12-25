import { useState, type ComponentProps, type Ref } from 'react'
import { ColumnPanel } from '../ColumnPanel'
import { DateField } from '../DateField'
import { dateLabel, isoDate } from '../dates'
import { Icon } from '../layout/Icon'
import { SelectControl } from '../SelectControl'
import { presets, validate } from './period'
import './Toolbar.css'

const periodOptions = [
  ...presets.map(value => ({ value, label: `${value} дней` })),
  { value: 'custom', label: 'Свои даты' },
]

type FilterOption = { value: string; label: string }

type FilterProps<Option extends FilterOption> = {
  kind: 'select' | 'segments'
  label: string
  title?: string
  options: readonly Option[]
  value: Option['value']
  onChange: (option: Option) => void
}

type Props<Option extends FilterOption> = PeriodProps & {
  inert?: boolean
  search: string
  searchRef?: Ref<HTMLInputElement>
  onSearch: (value: string) => void
  store: string
  stores: { slug: string; name: string }[]
  allStores: string
  onStore: (value: string) => void
  filter: FilterProps<Option>
  columns: ComponentProps<typeof ColumnPanel>
}

type PeriodProps = {
  period: string
  query: URLSearchParams
  applied?: { period_from: string; period_to: string; last_complete_day?: string }
  loading: boolean
  onApply: (next: URLSearchParams) => void
}

function ProductFilter<Option extends FilterOption>({ kind, label, title, options, value, onChange }: FilterProps<Option>) {
  if (kind === 'select') {
    return <select className="ue1c-select economics-toolbar-filter" aria-label={label} title={title} value={value}
      onChange={event => {
        const selected = options.find(option => option.value === event.target.value)
        if (selected) onChange(selected)
      }}>
      {options.map(option => <option key={option.value} value={option.value}>{option.label}</option>)}
    </select>
  }
  return <div className="ue1c-segments economics-toolbar-filter" role="group" aria-label={label}>
    {options.map(option => <button key={option.value} type="button"
      className={'ue1c-segment' + (option.value === value ? ' is-active' : '')} aria-pressed={option.value === value}
      onClick={() => onChange(option)}>{option.label}</button>)}
  </div>
}

function PeriodFields({ period, applied, query, loading, onApply }: PeriodProps) {
  const [draft, setDraft] = useState<{ start: string; end: string } | null>(null)
  const start = draft?.start ?? dateLabel(applied?.period_from ?? query.get('date_from') ?? '')
  const end = draft?.end ?? dateLabel(applied?.period_to ?? query.get('date_to') ?? '')
  const error = validate(start, end, applied?.last_complete_day)

  function apply(value: string) {
    const next = new URLSearchParams(query)
    next.delete('date_from')
    next.delete('date_to')
    if (value === 'custom') {
      if (loading || error) return
      next.delete('period_days')
      next.set('date_from', isoDate(start))
      next.set('date_to', isoDate(end))
    } else next.set('period_days', value)
    setDraft(null)
    onApply(next)
  }

  return <>
    <div className="ue1c-period-select">
      <span aria-hidden="true">Период</span>
      <SelectControl label="Период экономики" options={periodOptions} value={draft ? 'custom' : period}
        onChange={value => {
          if (value === 'custom') setDraft({ start, end })
          else apply(value)
        }} />
    </div>
    <form className="ue1c-period-range" aria-label="Диапазон экономики и рекламы" aria-busy={loading}
      onSubmit={event => { event.preventDefault(); apply('custom') }}>
      <DateField shortLabel="С" label="Начало периода" value={start} onChange={start => setDraft({ start, end })} />
      <span className="ue1c-period-separator" aria-hidden="true">—</span>
      <DateField shortLabel="По" label="Конец периода" value={end} onChange={end => setDraft({ start, end })} />
      <button className="ue1c-period-apply btn-primary" type="submit" disabled={loading || !!error}>Применить</button>
    </form>
    {draft && error && <span className="period-error" role="alert">{error}</span>}
  </>
}

export function Toolbar<Option extends FilterOption>({
  inert, search, searchRef, onSearch, store, stores, allStores, onStore, filter, columns, ...periodFields
}: Props<Option>) {
  const { query } = periodFields
  const key = JSON.stringify(['period_days', 'date_from', 'date_to'].map(name => query.get(name)))
  return <div className="ue1c-toolbar economics-toolbar" inert={inert} aria-hidden={inert}>
    <label className="ue1c-field ue1c-search-field">
      <span aria-hidden="true"><Icon name="search" className="column-icon" /></span>
      <input type="search" placeholder="Поиск по всем столбцам" aria-label="Поиск по всем столбцам таблицы"
        autoComplete="off" value={search} ref={searchRef} onChange={event => onSearch(event.target.value)} />
    </label>
    <select className="ue1c-select economics-toolbar-store" aria-label="Магазин" value={store}
      onChange={event => onStore(event.target.value)}>
      <option value={allStores}>Все магазины</option>
      {stores.map(({ slug, name }) => <option key={slug} value={slug}>{name}</option>)}
    </select>
    <ProductFilter {...filter} />
    <PeriodFields key={key} {...periodFields} />
    <ColumnPanel {...columns} />
  </div>
}
