import { useRef } from 'react'
import { MetricBadge } from './MetricBadge'
import { isTextColumn, type CommentState, type Metric, type ProductInfo, type TableColumn, type TableColumnSlot, type TableProps } from './tableModel'
import { Copy, Failure, Photo, Shimmer, Value } from './ui'

function stockStatusCategory(label: string) {
  const status = label.trim().toLowerCase()
  if (status === 'good' || status === 'normal') return 'normal'
  if (status === 'low' || status === 'мало' || /^short\d*$/.test(status)) return 'low'
  return status === 'over' ? 'over' : 'unknown'
}

function MetricValue({column, metric, total}: {column: TableColumn; metric: Metric; total?: boolean}) {
  if (metric.loading) return <Shimmer label={total ? 'Загружаем итоги' : 'Загружаем показатель'} />
  const {formatted, cell} = metric
  const value = <Value formatted={formatted} cell={cell} suffix={column.suffix} />
  const kind = column.kind
  if (kind === 'drr') {
    const drr = Number.parseFloat(formatted?.replace(',', '.') ?? String(cell?.value))
    return <span className={'ue1c-drr' + (drr >= 18 ? ' is-high' : drr >= 12 ? ' is-medium' : '')}>{value}</span>
  }
  if (kind === 'fbs' || kind === 'fbo' || kind === 'warehouse')
    return <span className={'ue1c-stock-channel is-' + kind}>{value}</span>
  if (!total && (kind === 'status' || kind === 'code')) {
    const label = formatted ?? cell?.value
    if (kind === 'status' && label === '') return <Value formatted="—" />
    if (label != null && label !== '—' && label !== '') {
      const className = kind === 'code' ? 'ue1c-code-pill' : 'ue1c-tag-status is-' + stockStatusCategory(String(label))
      return <MetricBadge className={className}>{value}</MetricBadge>
    }
  }
  return kind === 'text' && formatted ? formatted : value
}

function metricClass(column: TableColumn, {cell, formatted, title}: Metric) {
  const negative = formatted ? formatted.startsWith('-') : Number(cell?.value) < 0
  return [
    isTextColumn(column) ? '' : 'ue1c-num',
    title || cell?.partial || formatted?.startsWith('≥') ? 'ue1c-partial-cell' : '',
    column.kind === 'roi' && negative ? 'ue1c-roi-negative' : '',
  ].join(' ')
}

function CommentField({state, article}: {state?: CommentState; article: string}) {
  if (state?.loading) return <Shimmer label="Загружаем комментарий" />
  return <>
    <textarea className="ue1c-comment-input" maxLength={480} disabled={!state?.onChange || state.pending}
      aria-label={state?.label ?? 'Комментарий: ' + article} placeholder="Добавить комментарий…"
      value={state?.value ?? ''} onChange={event => state?.onChange?.(event.target.value)} onBlur={state?.onBlur}
      onKeyDown={state?.blurOnEnter ? event => {
        if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) return
        event.preventDefault()
        event.currentTarget.blur()
      } : undefined} />
    {state?.pending && <Shimmer label="Сохраняем комментарий" />}
    {state?.error && <Failure error={state.error} retry={state.onRetry ?? state.onBlur} />}
    {state?.saved && <small role="status">Комментарий сохранён</small>}
  </>
}

function NewnessCell({ id, product }: { id: string; product: ProductInfo }) {
  const { loading, isNew, age, ageTitle } = product
  return <td className="ue1c-newness" data-measure-role="cell" data-measure-id={id}>
    {loading ? <Shimmer label="Загружаем показатель" /> : <>
      {isNew == null ? '—' : <MetricBadge className={'ue1c-new-badge' + (isNew ? ' is-new' : '')} title={ageTitle}>
        {isNew ? 'Новинка' : 'Обычный'}
      </MetricBadge>}
      {age && <small>{age}</small>}
    </>}
  </td>
}

function ProductCell({product, open}: {product: ProductInfo; open: (button: HTMLButtonElement) => void}) {
  const trigger = useRef<HTMLButtonElement>(null)
  return <div className="ue1c-product" onClick={event => {
    if (event.target instanceof Element && !event.target.closest('button')) trigger.current?.click()
  }}>
    <Photo className="ue1c-product-thumb" src={product.image} name={product.title} />
    <div>
      <button ref={trigger} className="ue1c-product-name" type="button" title={product.tooltip || product.title}
        data-product-key={product.key} onClick={event => open(event.currentTarget)}>{product.title}</button>
      <div className="ue1c-product-meta">
        <span className="ue1c-product-id"><span>Арт.</span>{' '}
          <Copy text={product.article} label="Скопировать артикул" showIcon />
        </span>
        {!product.barcode || product.barcode === '—' ? <span className="economics-missing-barcode">Баркод —</span>
          : <span className="ue1c-product-id"><span>Баркод</span>{' '}
            <Copy text={product.barcode} label="Скопировать баркод" showIcon />
          </span>}
        {product.storeLoading ? <Shimmer label="Загружаем кабинет" /> : <span>{product.store}</span>}
        {product.rating && <span>★ <Value formatted={product.rating} /></span>}
        {product.reviews && <span><Value formatted={product.reviews} /> отзывов</span>}
        {product.priceLoading ? <Shimmer label="Загружаем цену покупателя" /> : product.price && <span title="Цена покупателя">
          <Value formatted={product.price} />{product.estimated ? ' · оценка' : ''}
        </span>}
      </div>
    </div>
  </div>
}

export function TableTotal({ column, group, first, rowCount }: TableColumnSlot & { rowCount: number }) {
  return <th data-column-group={group.key} data-measure-role="total" data-measure-id={column.id}
    scope={column.kind === 'product' ? 'row' : undefined} title={column.total?.title}
    className={group.nested ? (first ? 'ue1c-group-start ' : '') + metricClass(column, column.total ?? {}) : undefined}>
    {column.kind === 'product' ? 'Итого · ' + rowCount : column.total
      ? <MetricValue column={column} metric={column.total} total /> : '—'}
  </th>
}

type RowProps<Row> = Pick<TableProps<Row>, 'selectedKey' | 'onOpen' | 'read' | 'comment'> & {
  row: Row
  product: ProductInfo
  columns: TableColumnSlot[]
}

export function TableRow<Row>({ row, product, columns, selectedKey, onOpen, read, comment }: RowProps<Row>) {
  return <tr data-product-key={product.key} className={product.key === selectedKey ? 'is-selected' : undefined}>
    {columns.map(({ column, group, first }) => {
      const { id, kind } = column
      if (kind === 'product') return <td key={id} data-measure-role="cell" data-measure-id={id}>
        {product.detailsLoading ? <Shimmer label="Загружаем товар" /> :
          <ProductCell product={product} open={button => onOpen(row, button)} />}
      </td>
      if (kind === 'comment') return <td key={id} className="ue1c-col-comments" data-measure-role="cell" data-measure-id={id}>
        <CommentField state={comment?.(row)} article={product.article} />
      </td>
      if (kind === 'newness') return <NewnessCell key={id} id={id} product={product} />
      const metric = read(row, id)
      return <td key={id} data-column-group={group.key} data-value-column={id} title={metric.title}
        data-measure-role="cell" data-measure-id={id}
        className={'ue1c-col-' + group.key + (first ? ' ue1c-group-start ' : ' ') + metricClass(column, metric)}>
        <MetricValue column={column} metric={metric} />
      </td>
    })}
  </tr>
}
