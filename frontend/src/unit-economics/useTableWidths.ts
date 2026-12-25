import { useLayoutEffect, useRef, useState } from 'react'
import { measureTableColumns } from './measureTableColumns'
import type { TableProps } from './tableModel'

function allocateColumnWidths(
  groups: TableProps<unknown>['groups'],
  minimum: ReturnType<typeof measureTableColumns>,
  availableWidth: number,
  viewportWidth: number,
) {
  const columns = groups.flatMap(group => group.columns)
  function withManualCommentWidths(widths: number[]) {
    return columns.map((column, index) => column.kind === 'comment' ? column.width : widths[index])
  }
  let widths = withManualCommentWidths(minimum.singleLine)
  let remaining = availableWidth - widths.reduce((sum, width) => sum + width, 0)
  if (remaining < 0) {
    widths = withManualCommentWidths(minimum.compact)
    remaining = availableWidth - widths.reduce((sum, width) => sum + width, 0)
  }
  if (remaining > 0) {
    const productLimit = viewportWidth <= 760 ? viewportWidth / 2 : 520
    const productExtra = Math.min(remaining, productLimit - widths[0])
    widths[0] += productExtra
    const metricColumns = columns.flatMap((column, index) =>
      column.kind === 'comment' || column.kind === 'product' ? [] : [index])
    for (const index of metricColumns) widths[index] += (remaining - productExtra) / metricColumns.length
  }
  return widths
}

export function useTableWidths<Row>(props: TableProps<Row>) {
  const table = useRef<HTMLTableElement>(null)
  const last = useRef<{ key: string; rows: Row[]; minimum: ReturnType<typeof measureTableColumns> } | null>(null)
  const [widths, setWidths] = useState<number[]>([])
  useLayoutEffect(() => {
    const element = table.current!
    if (!element.offsetWidth) return
    const { rows, groups, scale } = props
    function update() {
      const language = element.closest('[lang]')?.getAttribute('lang')
      const key = JSON.stringify([innerWidth, innerHeight, language, scale, groups.map(group => [
        group.label, group.columns.map(column => [
          column.id, column.label, column.shortLabel, column.hyphenatedLabel, column.kind,
          column.suffix, column.total, Boolean(column.filter),
        ]),
      ])])
      const previous = last.current
      const unchanged = previous?.key === key && previous.rows.length === rows.length &&
        (previous.rows === rows || rows.every((row, index) => row === previous.rows[index]))
      const minimum = unchanged ? previous.minimum : measureTableColumns(element, props)
      last.current = {key, rows, minimum}
      const next = allocateColumnWidths(groups, minimum, element.parentElement!.clientWidth, innerWidth)
      if (next.length !== widths.length || next.some((width, index) => width !== widths[index])) setWidths(next)
    }
    function onStylesheet(event: Event) {
      if (!(event.target instanceof HTMLLinkElement) || event.target.rel !== 'stylesheet') return
      last.current = null
      update()
    }
    update()
    document.addEventListener('load', onStylesheet, true)
    window.addEventListener('resize', update)
    const observer = new ResizeObserver(update)
    observer.observe(element.parentElement!)
    return () => {
      observer.disconnect()
      document.removeEventListener('load', onStylesheet, true)
      window.removeEventListener('resize', update)
    }
  })
  return { table, widths }
}
