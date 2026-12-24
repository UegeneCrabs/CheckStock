import { fireEvent, screen, waitFor } from '@testing-library/react'
import { expect } from 'vitest'

export function choosePeriod(value: string) {
  fireEvent.click(screen.getByRole('combobox', { name: 'Период экономики' }))
  fireEvent.click(screen.getByRole('option', { name: value === 'custom' ? 'Свои даты' : `${value} дней` }))
}

export async function checkRange(
  { queries, ready }: { queries: () => string[]; ready: () => Promise<void> },
  from: string, to: string, error: string, suffix = '',
) {
  // Given
  await ready()
  const start = screen.getByLabelText('Начало периода')
  const end = screen.getByLabelText('Конец периода')
  const apply = screen.getByRole('button', { name: 'Применить' })

  // When
  fireEvent.change(start, { target: { value: from } })
  expect(end).toHaveProperty('value', '17.12.2026')
  fireEvent.change(end, { target: { value: to } })
  expect(screen.getByRole('combobox', { name: 'Период экономики' }).textContent).toBe('Свои даты')
  expect(queries()).toHaveLength(1)
  fireEvent.click(apply)

  // Then
  if (error) {
    expect(screen.getByRole('alert').textContent).toContain(error)
    expect(queries()).toHaveLength(1)
    from = '09.12.2026'
    to = '17.12.2026'
    fireEvent.change(start, { target: { value: from } })
    fireEvent.change(end, { target: { value: to } })
    expect(screen.queryByRole('alert')).toBeNull()
    fireEvent.click(apply)
  }
  await waitFor(() => expect(queries()).toHaveLength(2))
  const iso = (value: string) => value.split('.').reverse().join('-')
  expect(queries()[1]).toBe('date_from=' + iso(from) + '&date_to=' + iso(to) + suffix)
}
