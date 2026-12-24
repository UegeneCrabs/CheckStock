import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { ProductTable, type TableGroup } from '../../src/unit-economics/ProductTable'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

function fixture(count: number) {
  vi.stubGlobal('fetch', vi.fn())
  const rows = Array.from({length: count}, (_, i) => ({
    key: String(i), title: 'Товар ' + i, article: 'A', store: 'Юг',
    isNew: true, age: '4 дн.',
  }))
  return { rows, label: 'Товары', product: (row: typeof rows[number]) => row,
    page: 2, size: 20, onSize: vi.fn(), onPage: vi.fn(), onOpen: vi.fn(), onSort: vi.fn() }
}

const product: TableGroup = {key: 'product', label: 'Товар',
  columns: [{id: 'p', label: 'Товар', width: 200, kind: 'product'}]}

// allureid: 1997be42-3576-451a-ae64-b2ce3c684aa9
it('период и текущий ROI с одной подписью имеют независимые ID и готовые итоги', () => {
  // Given
  const props = fixture(22)
  const roi = {label: 'ROI', width: 80, kind: 'roi'} as const
  const period = {key: 'period', label: 'Период', nested: true, columns: [
    {...roi, id: 'period.roi'}, {id: 'turnover', label: 'ТО', width: 110, total: {formatted: '910 ₽'}},
  ]}
  const current = {key: 'today', label: 'Сегодня', nested: true, columns: [{...roi, id: 'today.roi'}]}
  const read = (row: typeof props.rows[number], id: string) => {
    if (id === 'turnover') return {formatted: (row.key === '20' ? 10 : row.key === '21' ? 20 : 44) + ' ₽'}
    return {formatted: id === 'period.roi' ? '12%' : '3%'}
  }
  const view = render(<ProductTable {...props} groups={[product,current,period]} read={read} />)
  // When
  view.rerender(<ProductTable {...props} groups={[product,period,current]} read={read} />)
  fireEvent.click(screen.getAllByLabelText('Сортировка · ROI')[0])
  fireEvent.click(screen.getByText('Товар 21'))
  // Then
  expect(props.onSort).toHaveBeenCalledWith('period.roi', -1)
  expect(props.onOpen.mock.calls[0][0].key).toBe('21')
  expect(Array.from(document.querySelectorAll('tbody tr:first-child td'), el => el.textContent).slice(1))
    .toEqual(['12%', '10 ₽', '3%'])
  expect(screen.getByText('20 ₽')).toBeTruthy()
  expect(screen.getByText('910 ₽')).toBeTruthy()
  expect(screen.getByText('Итого · 22')).toBeTruthy()
  expect(document.querySelectorAll('col')[2].style.width).toBe('110px')
  expect(fetch).not.toHaveBeenCalled()
})

// allureid: 798672c5-16c0-4848-bc23-01d140b9ce32
it('комментарий, возраст и прямой переход работают на последней странице', () => {
  // Given
  const props = fixture(21)
  const comment = {value: 'План', onChange: vi.fn(), onBlur: vi.fn()}
  const groups: TableGroup[] = [product,
    {key: 'note', label: 'Текст', columns: [{id: '19', label: 'Текст', kind: 'comment', width: 140}]},
    {key: 'age', label: 'Возраст', columns: [{id: '4', label: 'Возраст', kind: 'newness', width: 90}]},
    {key: 'money', label: 'Продажи', nested: true, columns: [{id: '7', label: 'ТО', width: 100, total: {formatted: '308 ₽'}}]}]
  const table = (order: TableGroup[]) => <ProductTable {...props} groups={order} numbered comment={() => comment}
    read={row => ({formatted: row.key === '20' ? '8 ₽' : '15 ₽'})} />
  const view = render(table([product, groups[2], groups[1], groups[3]]))
  // When
  view.rerender(table(groups))
  const field = screen.getByDisplayValue('План')
  fireEvent.change(field, {target: {value:'Новый'}})
  fireEvent.blur(field)
  fireEvent.click(screen.getByRole('button', {name:'1'}))
  // Then
  expect(comment.onChange).toHaveBeenCalledWith('Новый')
  expect(comment.onBlur).toHaveBeenCalledOnce()
  expect(props.onPage).toHaveBeenCalledWith(1)
  expect(field.closest('td')?.cellIndex).toBe(1)
  expect(document.querySelectorAll('col')[1].style.width).toBe('140px')
  expect(screen.getByText('8 ₽')).toBeTruthy()
  expect(screen.getByText('4 дн.')).toBeTruthy()
  expect(screen.getByText('308 ₽')).toBeTruthy()
  expect(screen.getByText('Итого · 21')).toBeTruthy()
  expect(fetch).not.toHaveBeenCalled()
})
