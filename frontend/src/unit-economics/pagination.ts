export type Pagination = {
  page: number
  size: number
  onPage: (page: number) => void
  onSize: (size: number) => void
  numbered?: boolean
}

export function pageRange(total: number, page: number, size: number) {
  const lastPage = Math.max(1, Math.ceil(total / size))
  const active = Math.min(page, lastPage)
  const start = (active - 1) * size
  return { total, active, lastPage, start, end: Math.min(total, start + size) }
}
