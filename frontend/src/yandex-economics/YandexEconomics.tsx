import { useEffect, useRef, useState } from 'react'
import { columnGroups, detailProduct, products, stores } from './demo'
import type { Product } from './demo'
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

function DateField({ label, shortLabel }: { label: string; shortLabel: string }) {
  const [value, setValue] = useState('')
  const picker = useRef<HTMLInputElement>(null)
  return <label>
    <span aria-hidden="true">{shortLabel}</span>
    <span className="report-date">
      <input type="text" inputMode="numeric" placeholder="дд.мм.гггг" aria-label={label}
        value={value} onChange={event => setValue(event.target.value)} />
      <input ref={picker} type="date" tabIndex={-1} aria-hidden="true" onChange={event =>
        setValue(event.target.value.split('-').reverse().join('.'))} />
      <button type="button" aria-label={`Открыть календарь: ${label}`} onClick={() => picker.current?.showPicker?.()} />
    </span>
  </label>
}

function Toolbar() {
  const [period, setPeriod] = useState('7')
  const [columnsOpen, setColumnsOpen] = useState(false)
  return <div className="ue1c-toolbar">
    <label className="ue1c-field ue1c-search-field">
      <span aria-hidden="true">⌕</span>
      <input type="search" placeholder="Поиск по всем столбцам" aria-label="Поиск по всем столбцам таблицы" autoComplete="off" />
    </label>
    <select className="ue1c-select" aria-label="Магазин">
      <option>Все магазины</option>
      {stores.map(store => <option key={store}>{store}</option>)}
    </select>
    <div className="ue1c-segments" role="group" aria-label="Фильтр состояния">
      <button className="ue1c-segment is-active" type="button" aria-pressed="true">Все</button>
      <button className="ue1c-segment" type="button">Товары в минус</button>
      <button className="ue1c-segment" type="button">Новинки</button>
    </div>
    <label className="ue1c-period-select">
      <span>Период</span>
      <select className="ue1c-select" aria-label="Период экономики" value={period}
        onChange={event => setPeriod(event.target.value)}>
        <option value="7">7 дней</option>
        <option value="14">14 дней</option>
        <option value="30">30 дней</option>
        <option value="custom">Свои даты</option>
      </select>
    </label>
    <div className="ue1c-period-range" role="group" aria-label="Диапазон экономики и рекламы" hidden={period !== 'custom'}>
      <DateField shortLabel="С" label="Начало периода" />
      <span className="ue1c-period-separator" aria-hidden="true">—</span>
      <DateField shortLabel="По" label="Конец периода" />
      <button className="ue1c-period-apply" type="button" disabled>Применить</button>
    </div>
    <div className="ue1c-column-settings">
      <button className="ue1c-ghost-button" type="button" aria-controls="yandex-column-panel"
        aria-expanded={columnsOpen} onClick={() => setColumnsOpen(!columnsOpen)}>Колонки</button>
      <div className="ue1c-column-panel" id="yandex-column-panel" role="region" aria-labelledby="yandex-column-title"
        hidden={!columnsOpen}>
        <strong id="yandex-column-title">Порядок и видимость</strong>
        {columnGroups.map(({ key, label }) => <div className="ue1c-column-option" key={key}>
          <span className="ue1c-column-grip" aria-hidden="true">⋮⋮</span>
          <label><input type="checkbox" defaultChecked disabled />{label}</label>
          <div>
            <button type="button" disabled aria-label={`Выше: ${label}`}>↑</button>
            <button type="button" disabled aria-label={`Ниже: ${label}`}>↓</button>
          </div>
        </div>)}
      </div>
    </div>
  </div>
}

type LayoutProps = {
  listing?: Listing
  initialPriceConfirmation?: boolean
}

export default function YandexEconomics({
  listing = { status: 'filled' },
  initialPriceConfirmation = false,
}: LayoutProps) {
  const [selected, setSelected] = useState<Product | null>(initialPriceConfirmation ? detailProduct : null)
  const trigger = useRef<HTMLButtonElement | null>(null)
  const rows = listing.status === 'filled' ? products : []

  useEffect(() => {
    document.title = 'CheckStock — Юнит-экономика 1С — Яндекс Маркет'
  }, [])

  function open(product: Product, button: HTMLButtonElement) {
    trigger.current = button
    setSelected(product)
  }

  function close() {
    setSelected(null)
    trigger.current?.focus()
  }

  return <div className="content--unit-1c yandex-economics">
    {styles.map(href => <link key={href} rel="stylesheet" href={href} />)}
    <section className={`ue1c-page is-yandex-economics has-totals${selected ? ' has-detail' : ''}`}
      aria-label="Юнит-экономика Яндекс Маркет">
      <Toolbar />
      <ProductTable listing={listing} rows={rows} selected={selected} onOpen={open} />
      {selected && <ProductDrawer key={selected.article} product={selected}
        initialPriceConfirmation={initialPriceConfirmation} onClose={close} />}
    </section>
  </div>
}
