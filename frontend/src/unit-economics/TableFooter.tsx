import type { pageRange, Pagination } from './pagination'

type Props = Omit<Pagination, 'page'> & ReturnType<typeof pageRange>

export function TableFooter({ total, active, lastPage, start, end, size, numbered, onSize, onPage }: Props) {
  const pages = numbered ? [...new Set([1, active - 1, active, active + 1, lastPage])]
    .filter(n => n > 0 && n <= lastPage) : [active]

  return <footer className="ue1c-table-footer">
    <span>{total ? `Показано ${start + 1}–${end} из ${total}` : 'Показано 0 товаров'}</span>
    <div className="ue1c-footer-actions">
      <label className="ue1c-page-size">На странице
        <select aria-label="Товаров на странице" value={size} onChange={event => { onSize(Number(event.target.value)); onPage(1) }}>
          <option>20</option><option>50</option><option>100</option>
        </select>
      </label>
      <nav className="ue1c-pagination" aria-label="Страницы">
        <button className="ue1c-page-button" type="button" aria-label="Предыдущая страница" disabled={active === 1} onClick={() => onPage(active - 1)}>‹</button>
        {total > 0 && pages.map(n => <button key={n} type="button"
          className={'ue1c-page-button' + (active === n ? ' is-current' : '')}
          aria-current={active === n ? 'page' : undefined} onClick={() => onPage(n)}>{n}</button>)}
        <button className="ue1c-page-button" type="button" aria-label="Следующая страница" disabled={active === lastPage} onClick={() => onPage(active + 1)}>›</button>
      </nav>
    </div>
  </footer>
}
