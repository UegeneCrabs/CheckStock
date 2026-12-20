import type { MouseEvent } from 'react'
import { columnGroups, detailProduct, metricGroups, totals } from './demo'
import type { Product } from './demo'

export type Listing = { status: 'filled' | 'loading' | 'empty' } | { status: 'error'; message: string }

type TableProps = {
  listing: Listing
  rows: readonly Product[]
  selected: Product | null
  onOpen: (product: Product, trigger: HTMLButtonElement) => void
}

function HeaderLabel({ label, help }: { label: string; help?: string }) {
  return <span className="tf-th-inner">
    <span className="tf-th-label">{label}
      {help && <span className="ue1c-header-help" title={help} aria-hidden="true">?</span>}
    </span>
    <span className="tf-btn" aria-hidden="true">
      <svg width="12" height="12" viewBox="0 0 16 16" fill="none" stroke="currentColor">
        <path d="M2.5 3h11L9.5 8v4l-3 1V8z" strokeLinejoin="round" />
      </svg>
    </span>
  </span>
}

function MetricValue({ group, index, value }: { group: string; index: number; value: string }) {
  if (group === 'advertising' && index === 0) {
    const drr = Number.parseFloat(value.replace(',', '.'))
    return <span className={`ue1c-drr${drr >= 18 ? ' is-high' : drr >= 12 ? ' is-medium' : ''}`}>{value}</span>
  }
  if (group === 'stock' && index >= 1 && index <= 3) {
    const channel = ['is-fbs', 'is-fbo', ''][index - 1]
    return <span className={`ue1c-stock-channel ${channel}`}>{value}</span>
  }
  if (group === 'tag' && index === 2) return <span className="ue1c-tag-status is-unknown">{value}</span>
  if (group === 'tag' && index === 4) return <span className="ue1c-code-pill">{value}</span>
  if (group === 'current' || group === 'actual' || (group === 'stock' && [0, 4].includes(index)) ||
    (group === 'advertising' && index === 1) || (group === 'tag' && index === 0)) return <strong>{value}</strong>
  return value
}

function ProductRow({ product, selected, onOpen }: {
  product: Product
  selected: boolean
  onOpen: TableProps['onOpen']
}) {
  function open(event: MouseEvent<HTMLButtonElement>) {
    onOpen(product, event.currentTarget)
  }
  return <tr className={selected ? 'is-selected' : undefined}>
    <td>
      <div className="ue1c-product">
        <span className="ue1c-product-thumb" aria-hidden="true">{product.thumbnail}</span>
        <div>
          <button className="ue1c-product-name" type="button" title={product.title}
            disabled={product !== detailProduct} onClick={open}>{product.title}</button>
          <div className="ue1c-product-meta">
            <span className="ue1c-copy-value">Арт. <strong>{product.article}</strong></span>
            <span className="ue1c-copy-value">Баркод <strong>{product.barcode}</strong></span>
            <span>{product.store}</span><span>★ {product.rating}</span><span>{product.reviews} отзывов</span>
          </div>
        </div>
      </div>
    </td>
    <td className="ue1c-newness">
      <span className={`ue1c-new-badge${product.isNew ? ' is-new' : ''}`}>
        {product.isNew === null ? '—' : product.isNew ? 'Новинка' : 'Обычный'}
      </span>
      {product.isNew === null && <small>Не проверен</small>}
    </td>
    <td className="ue1c-col-comments">
      <textarea className="ue1c-comment-input" aria-label={`Комментарий: ${product.article}`} placeholder="Добавить комментарий…" disabled />
    </td>
    {metricGroups.flatMap(({ key, columns }) => columns.map(({ label, text }, index) => {
      const value = product.metrics[key]?.[index] ?? '—'
      const partial = value.startsWith('≥') || (key === 'stock' && index >= 5 && value === '—')
      const negativeRoi = label === 'ROI, %' && value.startsWith('-')
      return <td key={`${key}-${label}`} data-column-group={key} className={[
        `ue1c-col-${key}`, text ? '' : 'ue1c-num', index === 0 ? 'ue1c-group-start' : '',
        partial ? 'ue1c-partial-cell' : '', negativeRoi ? 'ue1c-roi-negative' : '',
      ].join(' ')}>
        <MetricValue group={key} index={index} value={value} />
      </td>
    }))}
  </tr>
}

export function ProductTable({ listing, rows, selected, onOpen }: TableProps) {
  return <section className="ue1c-table-card" aria-label="Таблица товаров">
    <div className="ue1c-table-wrap" tabIndex={0} role="region" aria-label="Прокрутка таблицы товаров">
      <table className="data-table ue1c-redesign-table" aria-label="Товары Яндекс Маркета">
        <colgroup>
          {columnGroups.flatMap(({ key, columns }) => columns.map(({ label, width }) =>
            <col key={`${key}-${label}`} data-column-group={key} style={{ width }} />))}
        </colgroup>
        <thead>
          <tr className="ue1c-group-row">
            {columnGroups.map(({ key, label, columns }) => columns.length === 1
              ? <th key={key} scope="col" data-column-group={key} rowSpan={2}><HeaderLabel label={label} /></th>
              : <th key={key} data-column-group={key} colSpan={columns.length}
                className="ue1c-header-group ue1c-group-start">{label}</th>)}
          </tr>
          <tr className="ue1c-subhead-row">
            {metricGroups.flatMap(({ key, columns }) => columns.map(({ label, help, text }, index) =>
              <th key={`${key}-${label}`} scope="col" data-column-group={key}
                className={`${text ? '' : 'ue1c-num'} ${index === 0 ? 'ue1c-group-start' : ''}`}>
                <HeaderLabel label={label} help={help} />
              </th>))}
          </tr>
          <tr className="ue1c-totals-row">
            <th scope="row" data-column-group="product">Итого · {rows.length}</th>
            <th data-column-group="newness">—</th><th data-column-group="comments">—</th>
            {metricGroups.flatMap(({ key, columns }) => columns.map(({ label }, index) => {
              const value = (rows.length && totals[key][index]) || '—'
              return <th key={`${key}-${label}`} data-column-group={key}
                className={`ue1c-num${value.startsWith('≥') ? ' ue1c-partial-cell' : ''}`}>{value}</th>
            }))}
          </tr>
        </thead>
        <tbody>{rows.map(product => <ProductRow key={product.article} product={product}
          selected={product === selected} onOpen={onOpen} />)}</tbody>
      </table>
      {listing.status === 'loading' && <div className="ue1c-load-state" role="status">
        <i aria-hidden="true" /><strong>Загружаем данные Яндекс Маркета…</strong><span>Загружаем товары из каталога.</span>
      </div>}
      {listing.status === 'error' && <div className="ue1c-load-state ue1c-load-state--error" role="alert">
        <strong>Не удалось загрузить данные Яндекс Маркета</strong><span>{listing.message}</span>
        <button type="button" disabled>Повторить</button>
      </div>}
      {listing.status === 'empty' && <div className="ue1c-empty">Ничего не найдено. Измените поиск или фильтр.</div>}
    </div>
    <footer className="ue1c-table-footer">
      <span>{rows.length ? 'Показано 1–3 из 3 товара' : 'Показано 0 товаров'}</span>
      <div className="ue1c-footer-actions">
        <label className="ue1c-page-size">На странице
          <select aria-label="Товаров на странице" defaultValue="20">
            <option>20</option><option>50</option><option>100</option>
          </select>
        </label>
        <nav className="ue1c-pagination" aria-label="Страницы">
          <button className="ue1c-page-button" type="button" aria-label="Предыдущая страница" disabled>‹</button>
          {rows.length > 0 && <button className="ue1c-page-button is-current" type="button" aria-current="page">1</button>}
          <button className="ue1c-page-button" type="button" aria-label="Следующая страница" disabled>›</button>
        </nav>
      </div>
    </footer>
  </section>
}
