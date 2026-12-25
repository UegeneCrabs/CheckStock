import { useId, useRef } from 'react'
import { ColumnFilter } from '../ColumnFilter'
import { Icon } from '../layout/Icon'
import { TableTotal } from './TableCells'
import { isTextColumn, type TableColumn, type TableColumnSlot, type TableGroup, type TableProps } from './tableModel'

function ColumnHeading({ column, group, first, direction, resetSort, onSort }: TableColumnSlot & {
  direction: number
  resetSort?: boolean
  onSort: (direction: number) => void
}) {
  const hint = useId()
  const drag = useRef(0)
  const { label, help, disabled, filter, resize } = column
  const displayLabel = column.hyphenatedLabel ?? column.shortLabel ?? label
  const labelStyle = column.hyphenatedLabel ? { hyphens: 'manual' as const } : undefined
  const numeric = group.nested && !isTextColumn(column)
  const state = direction === -1 ? 'descending' : direction === 1 ? 'ascending' : 'none'
  const next = direction === 0 ? column.initialDirection ?? -1 : direction === -1 ? 1 : resetSort ? 0 : -1
  const className = group.nested ? (numeric ? 'ue1c-num ' : '') + (first ? 'ue1c-group-start' : '') : undefined
  return <th scope="col" aria-label={label} aria-sort={state} data-column-group={group.key}
    data-measure-role="heading" data-measure-id={column.id} rowSpan={group.nested ? undefined : 2} className={className}>
    <span className="tf-th-inner">
      {help ? <>
        <button type="button" className="economics-column-help" data-measure-part="label"
          aria-label={label} style={labelStyle} popoverTarget={hint}>{displayLabel}</button>
        <span id={hint} popover="auto" className="economics-column-explanation">{help}</span>
      </> : <span className="tf-th-label" data-measure-part="label" style={labelStyle} title={column.shortLabel && label}>
        {displayLabel}
      </span>}
      <span className="economics-column-actions" data-measure-part="actions">
        <button type="button" className="economics-column-sort" disabled={disabled} aria-label={'Сортировка · ' + label}
          title={direction === -1 ? 'По убыванию' : direction === 1 ? 'По возрастанию' : 'Без сортировки'}
          onClick={() => onSort(next)}>
          <Icon name={direction === -1 ? 'sortDown' : direction === 1 ? 'sortUp' : 'sort'} className="column-icon" />
        </button>
        {filter && <ColumnFilter label={label} disabled={!!disabled} numeric={numeric}
          direction={direction} resetSort={resetSort} {...filter} onSort={onSort} />}
      </span>
    </span>
    {resize && <button type="button" className="economics-column-resize"
      aria-label={'Изменить ширину · ' + label} title="Потяните за границу или используйте стрелки ← →"
      onPointerDown={event => {
        if (event.button !== 0) return
        event.currentTarget.setPointerCapture(event.pointerId)
        drag.current = event.clientX
      }}
      onPointerMove={event => {
        if (!event.currentTarget.hasPointerCapture(event.pointerId)) return
        resize(event.clientX - drag.current)
        drag.current = event.clientX
      }}
      onKeyDown={event => {
        if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return
        event.preventDefault()
        resize(event.key === 'ArrowLeft' ? -10 : 10)
      }} />}
  </th>
}

type Props = Pick<TableProps<unknown>, 'groups' | 'sort' | 'resetSort' | 'onSort'> & {
  columns: TableColumnSlot[]
  rowCount: number
}

export function TableHeader({ groups, columns, rowCount, sort, resetSort, onSort }: Props) {
  function heading(group: TableGroup, column: TableColumn, index: number) {
    return <ColumnHeading key={column.id} column={column} group={group} first={index === 0}
      direction={sort?.id === column.id ? sort.direction : 0} resetSort={resetSort ?? false}
      onSort={direction => onSort(column.id, direction)} />
  }

  return <thead>
    <tr className="ue1c-group-row">
      {groups.map(group => group.nested
        ? <th key={group.key} data-column-group={group.key} colSpan={group.columns.length}
          data-measure-role="group" data-measure-id={group.key} className="ue1c-header-group ue1c-group-start">{group.label}</th>
        : heading(group, group.columns[0], 0))}
    </tr>
    <tr className="ue1c-subhead-row">
      {groups.filter(group => group.nested).flatMap(group =>
        group.columns.map((column, index) => heading(group, column, index)))}
    </tr>
    <tr className="ue1c-totals-row">
      {columns.map(slot => <TableTotal key={slot.column.id} {...slot} rowCount={rowCount} />)}
    </tr>
  </thead>
}
