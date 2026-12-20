import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, it, vi } from 'vitest'
import YandexEconomics from '../../src/yandex-economics/YandexEconomics'

const name = 'Демонстрационный товар ЯМ с длинным названием для проверки переноса текста в закреплённой ячейке'
const loading = 'Загружаем данные Яндекс Маркета…'
const empty = 'Ничего не найдено. Измените поиск или фильтр.'
const error = 'Не удалось загрузить данные Яндекс Маркета'
const start = 'Начало периода'
const end = 'Конец периода'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

function row(text: string) {
  return within(screen.getByRole('row', { name: new RegExp(text) }))
}

// allureid: ad8ed480-803e-46d7-a0bb-712dcd76dc7e
it('различает новинку, отрицательную маржу, ноль, пропуск и частичное значение', () => {
  // Given, When
  render(<YandexEconomics />)

  // Then
  const table = within(screen.getByRole('table'))
  for (const group of [
    'Товар', 'Новинка', 'Комментарии', 'Текущая экономика', 'Экономика за 7 дней', 'Реклама за 7 дней', 'Тег', 'Остатки',
  ]) {
    expect(table.getByRole('columnheader', { name: group, exact: true })).toBeTruthy()
  }
  const columns = table.getByRole('row', { name: /Доставлено, шт\./ })
  const subheaders = within(columns).getAllByRole('columnheader')
  const stockIndex = (label: string) => subheaders.indexOf(within(columns).getByRole('columnheader', { name: label })) + 3
  const getStock = (sku: string, label: string) =>
    (screen.getByRole('row', { name: new RegExp(sku) }) as HTMLTableRowElement).cells[stockIndex(label)]?.textContent
  expect(row('DEMO-YM-01').getByText(name)).toBeTruthy()
  expect(row('DEMO-YM-01').getByText('Новинка')).toBeTruthy()
  expect(row('DEMO-YM-01').getByRole('cell', { name: /[-−]125[,.]50\s*₽/ })).toBeTruthy()
  expect(getStock('DEMO-YM-02', 'Доступно к продаже')).toBe('0')
  expect(getStock('DEMO-YM-03', 'Доступно к продаже')).toBe('—')
  expect(getStock('DEMO-YM-03', 'В пути на склады FBO')).toBe('≥ 5')
  expect(getStock('Итого · 3', 'В пути на склады FBO')).toBe('≥ 5')
  expect(table.getAllByRole('row', { name: /DEMO-YM-/ })).toHaveLength(3)
  expect(within(screen.getByRole('combobox', { name: 'Магазин' })).getAllByRole('option').map(o => o.textContent))
    .toEqual(['Все магазины', 'Демонстрационный кабинет ЯМ А', 'Демонстрационный кабинет ЯМ Б'])
  expect(screen.getByRole('navigation', { name: 'Страницы' })).toBeTruthy()
  expect(screen.queryByRole('tablist')).toBeNull()
})

// allureid: 25c2c8c0-8db8-41d7-b7b0-80eb0138f543
it('раскрывает диапазон дат и настройки колонок', async () => {
  // Given
  const user = userEvent.setup()
  render(<YandexEconomics />)
  const period = screen.getByRole('combobox', { name: 'Период экономики' })
  const columns = screen.getByRole('button', { name: 'Колонки' })

  // When
  await user.selectOptions(period, 'custom')
  fireEvent.change(screen.getByLabelText(start), { target: { value: '01.10.2026' } })
  fireEvent.change(screen.getByLabelText(end), { target: { value: '03.10.2026' } })
  await user.click(columns)

  // Then
  expect(screen.getByLabelText(start)).toHaveProperty('value', '01.10.2026')
  expect(screen.getByLabelText(end)).toHaveProperty('value', '03.10.2026')
  expect(screen.getByText('Порядок и видимость')).toBeTruthy()
  expect(screen.getByRole('checkbox', { name: 'Остатки' })).toBeTruthy()

  // When
  await user.selectOptions(period, '7')
  columns.focus()
  await user.keyboard('{Enter}')

  // Then
  expect(screen.queryByRole('textbox', { name: start })).toBeNull()
  expect(screen.queryByRole('region', { name: 'Порядок и видимость' })).toBeNull()
  expect(columns.getAttribute('aria-expanded')).toBe('false')
  await user.keyboard(' ')
  expect(columns.getAttribute('aria-expanded')).toBe('true')
})

// allureid: b263cb2e-e8c8-431f-8553-8aa4b6652bf0
it('открывает карточку, переключает вкладки и возвращает фокус после Escape', async () => {
  // Given
  const user = userEvent.setup()
  render(<YandexEconomics />)
  const open = screen.getByRole('button', { name })

  // When
  await user.click(open)

  // Then
  expect(screen.getByRole('heading', { name })).toBeTruthy()
  expect(screen.getByText('Расчёт чистой прибыли')).toBeTruthy()
  expect(within(screen.getByRole('combobox', { name: 'Модель работы' })).getAllByRole('option').map(o => o.textContent))
    .toEqual(['FBY', 'FBS'])
  expect(screen.getByRole('img', { name: /Динамика/ })).toBeTruthy()
  expect(screen.getByText('Общий ДРР')).toBeTruthy()
  expect(screen.getByText('История по дням')).toBeTruthy()

  // When
  await user.click(screen.getByRole('tab', { name: 'Параметры 1С' }))

  // Then
  expect(screen.getByText('Параметры расчёта')).toBeTruthy()
  expect(screen.getByRole('tab', { selected: true, name: 'Параметры 1С' })).toBeTruthy()
  await user.click(screen.getByRole('button', { name: 'Закрыть', exact: true }))
  expect(document.activeElement).toBe(open)

  // When
  await user.keyboard('{Enter}')
  screen.getByRole('tab', { name: 'Экономика' }).focus()
  await user.keyboard('{ArrowRight}')

  // Then
  expect(screen.getByRole('tab', { selected: true, name: 'Параметры 1С' })).toBe(document.activeElement)
  await user.keyboard('{ArrowLeft}')
  expect(screen.getByRole('tab', { selected: true, name: 'Экономика' })).toBe(document.activeElement)
  await user.keyboard('{Escape}')
  expect(screen.queryByRole('tablist')).toBeNull()
  expect(document.activeElement).toBe(open)
  await user.keyboard('{Enter}')
  expect(screen.getByRole('tab', { selected: true, name: 'Экономика' })).toBeTruthy()
})

// allureid: f4bb8e23-047c-49f5-90d9-4b8671ac8290
it('показывает индикатор и статус загрузки каталога ЯМ', () => {
  // Given, When
  render(<YandexEconomics listing={{ status: 'loading' }} />)

  // Then
  const status = within(screen.getByRole('status'))
  expect(status.getByText(loading)).toBeTruthy()
  expect(status.getByText('Загружаем товары из каталога.')).toBeTruthy()
  expect(screen.queryByText('DEMO-YM-01')).toBeNull()
  expect(screen.queryByText(empty)).toBeNull()
  expect(screen.queryByRole('alert')).toBeNull()
})

// allureid: d881aca2-a567-4d18-842c-82ae20788e2f
it('показывает пустой результат отдельно от загрузки и ошибки', () => {
  // Given, When
  render(<YandexEconomics listing={{ status: 'empty' }} />)

  // Then
  expect(screen.getByText(empty)).toBeTruthy()
  expect(screen.getByText('Показано 0 товаров')).toBeTruthy()
  expect(screen.queryByText('DEMO-YM-01')).toBeNull()
  expect(screen.queryByRole('status')).toBeNull()
  expect(screen.queryByRole('alert')).toBeNull()
})

// allureid: 019fcdb8-e929-47f6-92a8-b4e6bda0df6d
it('показывает ошибку загрузки с причиной и кнопкой повторения', () => {
  // Given, When
  const message = 'Тестовая ошибка загрузки каталога'
  render(<YandexEconomics listing={{ status: 'error', message }} />)

  // Then
  const alert = within(screen.getByRole('alert'))
  expect(alert.getByText(error)).toBeTruthy()
  expect(alert.getByText(message)).toBeTruthy()
  expect(alert.getByRole('button', { name: 'Повторить' })).toBeTruthy()
  expect(screen.queryByText('DEMO-YM-01')).toBeNull()
  expect(screen.queryByText(empty)).toBeNull()
  expect(screen.queryByRole('status')).toBeNull()
})

// allureid: 2c5f987a-db0a-4ff5-90e1-cd921ea50b57
it('показывает подтверждение цены без возможности отправки', async () => {
  // Given
  const fetch = vi.fn()
  vi.stubGlobal('fetch', fetch)
  const user = userEvent.setup()

  // When
  render(<YandexEconomics initialPriceConfirmation />)

  // Then
  const dialog = within(screen.getByRole('dialog', { name: 'Подтвердите изменение цены' }))
  expect(dialog.getByText(/Демонстрационный кабинет ЯМ А · DEMO-YM-01/)).toBeTruthy()
  expect(dialog.getByText(/Цена продавца:\s*1\s100 ₽/)).toBeTruthy()
  expect(dialog.getByText('Цена без СПП')).toBeTruthy()
  expect(dialog.getByText('1 000 ₽')).toBeTruthy()
  expect(dialog.getByText('→ 1 100 ₽')).toBeTruthy()
  expect(dialog.getByText(/общая цена.*FBY и FBS/)).toBeTruthy()
  expect(dialog.getByRole('button', { name: 'Закрыть подтверждение' })).toBeTruthy()
  const send = dialog.getByRole('button', { name: 'Подтвердить и отправить' })
  expect(send).toHaveProperty('disabled', true)
  await user.click(send)
  await user.click(dialog.getByRole('button', { name: 'Отмена' }))
  expect(screen.queryByRole('dialog', { name: 'Подтвердите изменение цены' })).toBeNull()
  expect(fetch).not.toHaveBeenCalled()
})
