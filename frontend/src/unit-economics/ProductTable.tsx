import type { CSSProperties } from 'react'
import { pageRange } from './pagination'
import { TableRow } from './TableCells'
import { TableFooter } from './TableFooter'
import { TableHeader } from './TableHeader'
import type { TableProps } from './tableModel'
import { Failure } from './ui'
import { useTableWidths } from './useTableWidths'
import './table.css'

export function ProductTable<Row>(props: TableProps<Row>) {
  const {groups, rows, page, size, onPage, onSize, scale = 100, tableScale = 100, sort, error, loading} = props
  const { table, widths } = useTableWidths(props)
  const columns = groups.flatMap(group => group.columns.map((column, index) => ({ column, group, first: index === 0 })))
  const range = pageRange(rows.length, page, size)
  const visible = rows.slice(range.start, range.end)
  return <>
    {props.failures?.map(({error, retry}) => <Failure key={error.message} error={error} retry={retry} />)}
    <section className="ue1c-table-card economics-table" aria-label="Таблица товаров">
      <div className="ue1c-table-wrap" tabIndex={0} role="region" aria-label="Прокрутка таблицы товаров">
        <table ref={table} className="data-table ue1c-redesign-table" aria-label={props.label}
          style={{
            width: widths.length ? widths.reduce((sum, width) => sum + width, 0) : undefined,
            '--economics-heading-scale': scale / 100,
          } as CSSProperties}>
          <colgroup>
            {columns.map(({ group, column }, index) => <col key={column.id} data-column-group={group.key}
              style={{ width: widths[index] ?? column.width }} />)}
          </colgroup>
          <TableHeader groups={groups} columns={columns} rowCount={rows.length}
            sort={sort} resetSort={props.resetSort} onSort={props.onSort} />
          <tbody style={{ '--economics-table-scale': tableScale / 100 } as CSSProperties}>
            {visible.map(row => {
              const product = props.product(row)
              return <TableRow key={product.key} row={row} product={product} columns={columns} selectedKey={props.selectedKey}
                onOpen={props.onOpen} read={props.read} comment={props.comment} />
            })}
          </tbody>
        </table>
        {loading && <div className="ue1c-load-state" role="status">
          <i aria-hidden="true" /><strong>{loading}</strong><span>Загружаем товары из каталога.</span>
        </div>}
        {error && <div className="ue1c-load-state ue1c-load-state--error" role="alert">
          <strong>{error.title}</strong><span>{error.message}</span>
          <button type="button" onClick={error.retry}>Повторить</button>
        </div>}
        {!loading && !error && !props.hideEmpty && !rows.length &&
          <div className="ue1c-empty">Ничего не найдено. Измените поиск или фильтр.</div>}
      </div>
      <TableFooter {...range} size={size} onPage={onPage} onSize={onSize} numbered={props.numbered} />
    </section>
  </>
}
