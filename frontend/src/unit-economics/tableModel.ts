import type { Cell } from './format'
import type { Pagination } from './pagination'

export type Metric = { formatted?: string; cell?: Cell; title?: string; loading?: boolean }
export type TableColumn = {
  id: string
  label: string
  shortLabel?: string
  hyphenatedLabel?: string
  width: number
  kind?: 'product' | 'comment' | 'newness' | 'roi' | 'drr' | 'fbs' | 'fbo' | 'warehouse' | 'status' | 'code' | 'text'
  suffix?: string
  help?: string
  total?: Metric
  disabled?: boolean
  initialDirection?: number
  resize?: (delta: number) => void
  filter?: {
    values: string[] | (() => string[])
    selection: ReadonlySet<string> | null
    onApply: (value: ReadonlySet<string> | null) => void
  }
}
export type TableGroup = { key: string; label: string; nested?: boolean; columns: TableColumn[] }
export type ProductInfo = {
  key: string; title: string; article: string; store: string; image?: string | null; barcode?: string | null
  rating?: string; reviews?: string; price?: string; estimated?: boolean; tooltip?: string
  isNew?: boolean | null; age?: string; ageTitle?: string; loading?: boolean
  detailsLoading?: boolean; priceLoading?: boolean; storeLoading?: boolean
}
export type CommentState = {
  value: string; label?: string; loading?: boolean; pending?: boolean; error?: Error; saved?: boolean
  blurOnEnter?: boolean; onChange?: (text: string) => void; onBlur?: () => void; onRetry?: () => void
}
export type TableProps<Row> = Pagination & {
  label: string
  groups: TableGroup[]
  rows: Row[]
  product: (row: Row) => ProductInfo
  read: (row: Row, id: string) => Metric
  comment?: (row: Row) => CommentState
  selectedKey?: string | null
  onOpen: (row: Row, trigger: HTMLButtonElement) => void
  sort?: { id: string; direction: number } | null
  onSort: (id: string, direction: number) => void
  resetSort?: boolean
  scale?: number
  tableScale?: number
  loading?: string
  failure?: {error: Error; retry: () => void}
  hideEmpty?: boolean
}

export type TableColumnSlot = { column: TableColumn; group: TableGroup; first: boolean }

export function isTextColumn(column: TableColumn) {
  return column.kind === 'text' || column.kind === 'status' || column.kind === 'code'
}
