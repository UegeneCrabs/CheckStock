import { isLargeAmount, valueText } from './format'
import { isTextColumn, type Metric, type TableColumn, type TableProps } from './tableModel'

function metricText(metric: Metric, column: TableColumn) {
  const { cell, formatted } = metric
  if (metric.loading) return '—'
  return valueText(cell?.value, column.suffix, formatted, cell?.prefix) +
    (cell?.partial && cell.value != null ? ' *' : '')
}

function horizontalInsets(style: CSSStyleDeclaration) {
  return parseFloat(style.paddingLeft) + parseFloat(style.paddingRight) +
    parseFloat(style.borderLeftWidth) + parseFloat(style.borderRightWidth)
}

function cellInsets(cell: Element) {
  const badge = cell.querySelector('[data-measure-part="badge"]')
  return horizontalInsets(getComputedStyle(cell)) + (badge ? horizontalInsets(getComputedStyle(badge)) : 0)
}

function textMeasurer(context: CanvasRenderingContext2D, element: Element, scale = 100) {
  const style = getComputedStyle(element)
  const size = parseFloat(style.fontSize) * 100 / scale
  context.font = style.fontWeight + ' ' + size.toFixed(3) + 'px ' + style.fontFamily
  context.letterSpacing = style.letterSpacing === 'normal' ? '0px' : style.letterSpacing
  const uppercase = style.textTransform === 'uppercase'
  // Canvas uses proportional digits even when the table displays tabular figures.
  const tabular = style.fontVariantNumeric.includes('tabular-nums')
  const widestDigit = tabular ? [...'0123456789'].reduce((widest, digit) =>
    context.measureText(digit).width > context.measureText(widest).width ? digit : widest) : ''
  const cache = new Map<string, number>()
  function measure(value: string) {
    let width = cache.get(value)
    if (width === undefined) {
      const label = uppercase ? value.toUpperCase() : value
      width = context.measureText(tabular ? label.replace(/\d/g, widestDigit) : label).width
      cache.set(value, width)
    }
    return width
  }
  function wrapped(value: string) {
    let best = measure(value)
    for (const match of value.matchAll(/ /g)) {
      best = Math.min(best, Math.max(measure(value.slice(0, match.index)), measure(value.slice(match.index + 1))))
    }
    return best
  }
  function amount(value: string) {
    return isLargeAmount(value) ? wrapped(value) : measure(value)
  }
  return { measure, wrapped, amount }
}

// Only heading text needs browser layout to measure language-dependent breaks.
const headingStyles = [
  'font-family', 'font-size', 'font-weight', 'font-style', 'font-kerning', 'font-variant-numeric',
  'line-height', 'letter-spacing', 'word-spacing', 'text-transform', 'white-space', 'text-wrap',
  'word-break', 'overflow-wrap', 'hyphens', 'hyphenate-character', 'hyphenate-limit-chars',
]

function measureHeadingText(probe: HTMLElement, label: Element) {
  const style = getComputedStyle(label)
  const values = headingStyles.map(property => [property, style.getPropertyValue(property)] as const)
  for (const [property, value] of values) probe.style.setProperty(property, value)
  probe.lang = label.closest('[lang]')?.getAttribute('lang') ?? ''
  probe.textContent = label.textContent

  probe.style.width = 'max-content'
  const natural = probe.getBoundingClientRect()
  const singleLine = Math.ceil(natural.width)
  const twoLineHeight = 2 * natural.height + 0.1
  probe.style.width = 'min-content'
  let minimum = Math.ceil(probe.getBoundingClientRect().width)
  let maximum = singleLine
  while (minimum < maximum) {
    const width = Math.floor((minimum + maximum) / 2)
    probe.style.width = width + 'px'
    if (probe.getBoundingClientRect().height <= twoLineHeight && probe.scrollWidth <= width) maximum = width
    else minimum = width + 1
  }
  return { compact: maximum, singleLine }
}

type MeasureRole = 'group' | 'heading' | 'total' | 'cell'

function elementsById(scope: ParentNode | undefined, role: MeasureRole) {
  const elements = scope?.querySelectorAll<HTMLTableCellElement>(`[data-measure-role="${role}"]`) ?? []
  return new Map(Array.from(elements, element => [element.dataset.measureId!, element]))
}

function measureColumn<Row>(
  context: CanvasRenderingContext2D,
  probe: HTMLElement,
  column: TableColumn,
  heading: HTMLTableCellElement,
  total: HTMLTableCellElement,
  cell: HTMLTableCellElement | undefined,
  { rows, read, tableScale }: TableProps<Row>,
) {
  const { kind } = column
  if (kind === 'product') return innerWidth > 1600 ? 236 : Math.min(194, innerWidth / 2)
  if (kind === 'comment') return column.width

  const label = heading.querySelector('[data-measure-part="label"]')!
  const actions = heading.querySelector('[data-measure-part="actions"]')!
  const labelWidth = measureHeadingText(probe, label).compact + horizontalInsets(getComputedStyle(label))
  const headingWidth = Math.max(labelWidth, actions.getBoundingClientRect().width)
    + horizontalInsets(getComputedStyle(heading)) + 2
  const totalFont = textMeasurer(context, total.querySelector('strong') ?? total)
  const totalWidth = totalFont.amount(metricText(column.total ?? {}, column)) + cellInsets(total) + 2
  const minimum = Math.max(headingWidth, totalWidth)
  if (!cell) return Math.ceil(minimum)

  const tight = kind === 'newness' || !isTextColumn(column)
  const padding = cellInsets(cell) + (tight ? 0 : 2)
  const sample = cell.querySelector('strong') ?? cell.querySelector('[data-measure-part="badge"]') ?? cell
  const font = textMeasurer(context, sample, tableScale)
  if (kind === 'newness') {
    return Math.ceil(Math.max(minimum, font.measure('Обычный') + padding, font.measure('Новинка') + padding))
  }

  let largest = 0
  for (const row of rows) {
    const text = metricText(read(row, column.id), column)
    const width = kind === 'text' ? font.wrapped(text) : font.amount(text)
    largest = Math.max(largest, width)
  }
  return Math.ceil(Math.max(minimum, Math.min(190, largest) + padding))
}

function fitGroup(widths: number[], headingWidth: number) {
  const content = widths.reduce((sum, width) => sum + width, 0)
  const extra = Math.ceil(Math.max(0, headingWidth - content) / widths.length)
  return widths.map(width => width + extra)
}

export function measureTableColumns<Row>(table: HTMLTableElement, props: TableProps<Row>) {
  const context = document.createElement('canvas').getContext('2d')!
  const head = table.tHead!
  const groupHeadings = elementsById(head, 'group')
  const headings = elementsById(head, 'heading')
  const totals = elementsById(head, 'total')
  const cells = elementsById(table.tBodies[0].rows[0], 'cell')
  const compact: number[] = []
  const singleLine: number[] = []
  const container = document.createElement('div')
  container.style.cssText = 'position:fixed;inset:0 auto auto 0;width:0;height:0;overflow:hidden;visibility:hidden'
  container.setAttribute('aria-hidden', 'true')
  const probe = document.createElement('div')
  probe.style.cssText = 'padding:0;border:0;margin:0'
  container.append(probe)
  document.body.append(container)
  try {
    for (const group of props.groups) {
      const widths = group.columns.map(column =>
        measureColumn(context, probe, column, headings.get(column.id)!, totals.get(column.id)!, cells.get(column.id), props))
      if (group.nested) {
        const heading = groupHeadings.get(group.key)!
        const groupWidth = measureHeadingText(probe, heading)
        const inset = horizontalInsets(getComputedStyle(heading)) + 2
        compact.push(...fitGroup(widths, groupWidth.compact + inset))
        singleLine.push(...fitGroup(widths, groupWidth.singleLine + inset))
      } else {
        compact.push(...widths)
        singleLine.push(...widths)
      }
    }
  } finally {
    container.remove()
  }

  return { compact, singleLine }
}
