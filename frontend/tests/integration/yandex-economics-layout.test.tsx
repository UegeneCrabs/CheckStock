import { act, cleanup, fireEvent, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, it, vi } from 'vitest'
import { aName, article, bName, base, calculated, calculations, calculationPath, cell, inboundName, missingName, network, open, pending } from '../fixtures/yandex-economics'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

// allureid: ad8ed480-803e-46d7-a0bb-712dcd76dc7e
it('объединяет строки по полному ключу и различает ноль, пропуск и частичное значение', async () => {
  // Given
  const waiting = pending()
  network(url => url.pathname === calculationPath ? waiting.response : undefined)

  // When
  open()

  // Then
  expect(screen.getByRole('status').textContent).toContain('Загружаем данные Яндекс Маркета…')
  expect(screen.queryByText(aName)).toBeNull()
  await waiting.finish(calculated(calculations))
  expect(await screen.findByText(aName)).toBeTruthy()
  const row = within(screen.getByRole('row', { name: /Маяк/ }))
  expect(row.getByText('Новинка')).toBeTruthy()
  expect(row.getByText(/870,00\s₽/)).toBeTruthy()
  expect(row.getByRole('cell', { name: /-125[,.]50\s*₽/ })).toBeTruthy()
  expect(cell(bName, 'Доступно к продаже')).toBe('0')
  expect(cell(inboundName, 'Доступно к продаже')).toBe('—')
  expect(cell(inboundName, 'В пути на склады FBO')).toBe('≥ 5')
  expect(cell('Итого · 3', 'В пути на склады FBO')).toBe('≥ 5')
  expect(screen.queryByText(missingName)).toBeNull()
  expect(within(screen.getByRole('combobox', { name: 'Магазин' })).getAllByRole('option').map(o => o.textContent))
    .toEqual(['Все магазины', 'Кабинет S', 'Кабинет T', 'Пустой кабинет U'])
})

// allureid: 25c2c8c0-8db8-41d7-b7b0-80eb0138f543
it('раскрывает диапазон дат и настройки колонок', async () => {
  // Given
  network()
  const user = userEvent.setup()
  open()
  const period = screen.getByRole('combobox', { name: 'Период экономики' })
  const columns = screen.getByRole('button', { name: 'Колонки' })

  // When
  await user.selectOptions(period, 'custom')
  fireEvent.change(screen.getByLabelText('Начало периода'), { target: { value: '01.10.2026' } })
  fireEvent.change(screen.getByLabelText('Конец периода'), { target: { value: '03.10.2026' } })
  await user.click(columns)

  // Then
  expect(screen.getByLabelText('Начало периода')).toHaveProperty('value', '01.10.2026')
  expect(screen.getByLabelText('Конец периода')).toHaveProperty('value', '03.10.2026')
  expect(screen.getByRole('checkbox', { name: 'Остатки' })).toHaveProperty('disabled', true)
  await user.selectOptions(period, '7')
  columns.focus()
  await user.keyboard('{Enter}')
  expect(screen.queryByRole('textbox', { name: 'Начало периода' })).toBeNull()
  expect(columns.getAttribute('aria-expanded')).toBe('false')
})

// allureid: b263cb2e-e8c8-431f-8553-8aa4b6652bf0
it('открывает любой товар по составному ключу и возвращает фокус после Escape', async () => {
  // Given
  const requests = network()
  const user = userEvent.setup()
  open()
  const first = await screen.findByRole('button', { name: aName })

  // When
  first.focus()
  await user.keyboard('{Enter}')

  // Then
  expect(await screen.findByRole('heading', { name: 'Расчёт чистой прибыли' })).toBeTruthy()
  const addressed = new URL(requests.mock.calls.at(-1)![0], 'https://ui.example.test')
  expect(addressed.searchParams.get('article')).toBe(article)
  expect(addressed.searchParams.get('store')).toBe('s')
  expect(addressed.searchParams.get('period_days')).toBe('7')
  screen.getByRole('tab', { name: 'Экономика' }).focus()
  await user.keyboard('{ArrowRight}')
  expect(screen.getByRole('tab', { name: 'Параметры 1С', selected: true })).toBe(document.activeElement)
  expect(screen.getByText('Параметры расчёта')).toBeTruthy()
  await user.keyboard('{Escape}')
  expect(screen.queryByRole('tablist')).toBeNull()
  expect(document.activeElement).toBe(first)
  const other = screen.getByRole('button', { name: inboundName })
  await user.click(other)
  expect(await screen.findByRole('heading', { name: inboundName })).toBeTruthy()
  await user.click(screen.getByRole('button', { name: 'Закрыть', exact: true }))
  expect(document.activeElement).toBe(other)
})

// allureid: f4bb8e23-047c-49f5-90d9-4b8671ac8290
it('показывает статус загрузки при незавершённом чтении каталога', async () => {
  // Given
  const response = pending()
  network(url => url.pathname === base ? response.response : undefined)

  // When
  await act(async () => open())

  // Then
  const status = within(screen.getByRole('status'))
  expect(status.getByText('Загружаем данные Яндекс Маркета…')).toBeTruthy()
  expect(screen.queryByText(aName)).toBeNull()
  expect(screen.queryByRole('alert')).toBeNull()
})

// allureid: d881aca2-a567-4d18-842c-82ae20788e2f
it('показывает отдельное пустое состояние при заполненном каталоге и складе', async () => {
  // Given
  network(url => url.pathname === calculationPath ? calculated([]) : undefined)

  // When
  open()

  // Then
  expect(await screen.findByText('Ничего не найдено. Измените поиск или фильтр.')).toBeTruthy()
  expect(screen.getByText('Показано 0 товаров')).toBeTruthy()
  expect(screen.queryByText(aName)).toBeNull()
  expect(screen.queryByRole('status')).toBeNull()
  expect(screen.queryByRole('alert')).toBeNull()
})

// allureid: 019fcdb8-e929-47f6-92a8-b4e6bda0df6d
it('показывает ошибку расчёта и восстанавливает данные при повторе', async () => {
  // Given
  let fail = true
  const waiting = pending()
  const requests = network(url => url.pathname === calculationPath
    ? fail ? Response.json({ ok: false, error: 'Тестовая ошибка расчёта' }, { status: 500 }) : waiting.response
    : undefined)

  // When
  open()
  const alert = within(await screen.findByRole('alert'))

  // Then
  expect(alert.getByText('Тестовая ошибка расчёта')).toBeTruthy()
  expect(screen.queryByText(aName)).toBeNull()
  fail = false
  fireEvent.click(alert.getByRole('button', { name: 'Повторить' }))
  expect(screen.getByRole('status').textContent).toContain('Загружаем данные Яндекс Маркета…')
  await waiting.finish(calculated(calculations))
  expect(await screen.findByText(aName)).toBeTruthy()
  expect(screen.queryByRole('alert')).toBeNull()
  const paths = requests.mock.calls.map(([path]) => path)
  expect(paths.filter(path => path.startsWith(calculationPath))).toEqual(Array(2).fill(calculationPath + '?period_days=7'))
  expect(paths.filter(path => path === base || path === base + '/stock')).toHaveLength(2)
})

// allureid: 2c5f987a-db0a-4ff5-90e1-cd921ea50b57
it('держит сохранение цены выключенным в карточке с реальными параметрами', async () => {
  // Given
  const fetch = network()
  const user = userEvent.setup()
  open()

  // When
  await user.click(await screen.findByRole('button', { name: aName }))

  // Then
  const save = await screen.findByRole('button', { name: 'Сохранить цену' })
  expect(save).toHaveProperty('disabled', true)
  const count = fetch.mock.calls.length
  await user.click(save)
  expect(fetch.mock.calls).toHaveLength(count)
})
