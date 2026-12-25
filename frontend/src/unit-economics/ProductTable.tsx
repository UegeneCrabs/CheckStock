import type { CSSProperties } from 'react'
import { useLayoutEffect, useState } from 'react'
import { pageRange } from './pagination'
import { TableRow } from './TableCells'
import { TableFooter } from './TableFooter'
import { TableHeader } from './TableHeader'
import type { TableProps } from './tableModel'
import { Failure, Shimmer } from './ui'
import { useTableWidths } from './useTableWidths'
import './table.css'

export function ProductTable<Row>(props: TableProps<Row>) {
  if (props.failure) return <Failure {...props.failure} />
  return <Table {...props} />
}

function Table<Row>(props: TableProps<Row>) {
  const {groups, rows, page, size, onPage, onSize, scale = 100, tableScale = 100, sort, loading} = props
  const { table, widths } = useTableWidths(props)
  const columns = groups.flatMap(group => group.columns.map((column, index) => ({ column, group, first: index === 0 })))
  const range = pageRange(rows.length, page, size)
  const visible = rows.slice(range.start, range.end)
  const showLoadingRows = Boolean(loading && !visible.length)
  const [loadingRowCount, setLoadingRowCount] = useState(1)
  useLayoutEffect(() => {
    if (!showLoadingRows) return
    const viewport = table.current?.parentElement
    const heading = table.current?.tHead
    const row = table.current?.tBodies[0]?.rows[0]
    if (!viewport || !heading || !row) return

    const measure = () => {
      const rowHeight = row.getBoundingClientRect().height
      if (rowHeight > 0) {
        const available = viewport.clientHeight - heading.getBoundingClientRect().height
        setLoadingRowCount(Math.max(1, Math.ceil(available / rowHeight)))
      }
    }

    measure()
    if (typeof ResizeObserver === 'undefined') return
    const observer = new ResizeObserver(measure)
    observer.observe(viewport)
    observer.observe(heading)
    observer.observe(row)
    return () => observer.disconnect()
  }, [showLoadingRows, table])

  return <section className="ue1c-table-card economics-table" aria-label="Таблица товаров">
      <div className={'ue1c-table-wrap' + (showLoadingRows ? ' is-loading' : '')}
        tabIndex={0} role="region" aria-label="Прокрутка таблицы товаров">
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
            {showLoadingRows && Array.from({length: loadingRowCount}, (_, index) => <tr key={index} className="economics-loading-row">
              {columns.map(({column}, columnIndex) => <td key={column.id}
                aria-hidden={index !== 0 || columnIndex !== 0}>
                <Shimmer label={loading} />
              </td>)}
            </tr>)}
            {visible.map(row => {
              const product = props.product(row)
              return <TableRow key={product.key} row={row} product={product} columns={columns} selectedKey={props.selectedKey}
                onOpen={props.onOpen} read={props.read} comment={props.comment} />
            })}
            {!loading && !props.hideEmpty && !rows.length &&
              <tr><td className="ue1c-empty" colSpan={columns.length}>Ничего не найдено. Измените поиск или фильтр.</td></tr>}
          </tbody>
        </table>
      </div>
      <TableFooter {...range} size={size} onPage={onPage} onSize={onSize} numbered={props.numbered} />
    </section>
}
