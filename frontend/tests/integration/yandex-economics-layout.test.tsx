import { act, cleanup, fireEvent, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, it, vi } from 'vitest'
import { aName, article, bName, base, calculated, calculations, calculationPath, catalogPath, cell, inboundName,
  missingName, network, open, pending, turnoverPath, turnovers } from '../fixtures/yandex-economics'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

// allureid: 543b0e8e-58fb-499f-9ea4-713c85672374
it('после возврата к периоду без выбранной строки Escape переводит фокус в поиск', async () => {
  // Given
  network(url => {
    if (url.pathname === calculationPath && !url.searchParams.has('article') &&
        url.searchParams.get('period_days') !== '14') return calculated(calculations.slice(1))
    if (url.pathname === turnoverPath && url.searchParams.get('period_days') !== '14') return turnovers(calculations.slice(1))
  })
  const user = userEvent.setup()
  open()
  await screen.findByText(bName)
  await user.click(screen.getByRole('combobox', { name: 'Период экономики' }))
  await user.click(screen.getByRole('option', { name: '14 дней' }))
  await user.click(await screen.findByText(aName))
  await screen.findByText('Расчёт чистой прибыли')

  // When
  await user.click(screen.getByText('Назад'))
  await screen.findByText(bName)
  expect(screen.queryByRole('button', { name: aName })).toBeNull()
  expect(screen.getByRole('heading', { name: aName })).toBeTruthy()
  await user.keyboard('{Escape}')

  // Then
  const search = screen.getByRole('searchbox')
  expect(document.activeElement).toBe(search)
  await user.keyboard(article)
  expect(search).toHaveProperty('value', article)
  expect(screen.getByText(bName)).toBeTruthy()
  expect(screen.queryByText(inboundName)).toBeNull()
  expect(screen.getByRole('combobox', { name: 'Период экономики' }).textContent).toBe('7 дней')
})

// allureid: ad8ed480-803e-46d7-a0bb-712dcd76dc7e
it('объединяет строки по полному ключу и различает ноль, пропуск и частичное значение', async () => {
  // Given
  const waiting = pending()
  const user = userEvent.setup()
  network(url => url.pathname === turnoverPath ? waiting.response : undefined)

  // When
  open()

  // Then
  expect(screen.getByRole('table').querySelector('tbody td .economics-skeleton')).toBeTruthy()
  expect(screen.queryByText(aName)).toBeNull()
  await waiting.finish(turnovers(calculations))
  expect(await screen.findByText(aName)).toBeTruthy()
  const row = within(screen.getByRole('row', { name: /Маяк/ }))
  const copyArticle = row.getByRole('button', { name: 'Скопировать артикул ' + article })
  expect(copyArticle.lastElementChild?.tagName).toBe('svg')
  await user.click(copyArticle)
  expect(await navigator.clipboard.readText()).toBe(article)
  const copyBarcode = row.getByRole('button', { name: 'Скопировать баркод 2000000000005' })
  await user.click(copyBarcode.querySelector('svg')!)
  expect(await navigator.clipboard.readText()).toBe('2000000000005')
  expect(screen.queryByRole('complementary')).toBeNull()
  for (const cell of document.querySelectorAll('tbody td.ue1c-num, .ue1c-totals-row th.ue1c-num')) {
    expect(cell.querySelector('strong')?.textContent).toBe(cell.textContent)
  }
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
  await screen.findByText(aName)

  // When
  const start = screen.getByLabelText('Начало периода')
  await user.clear(start)
  await user.type(start, '01')
  expect(start).toHaveProperty('value', '01.')
  await user.type(start, '102026')
  fireEvent.change(screen.getByLabelText('Конец периода'), { target: { value: '03.10.2026' } })
  await user.click(columns)

  // Then
  expect(screen.getByLabelText('Начало периода')).toHaveProperty('value', '01.10.2026')
  expect(screen.getByLabelText('Конец периода')).toHaveProperty('value', '03.10.2026')
  const percent = screen.getByRole('spinbutton', { name: 'Масштаб шапки в процентах' })
  await user.clear(percent)
  await user.type(percent, '160{Enter}')
  expect(percent).toHaveProperty('value', '160')
  await user.click(screen.getByRole('button', { name: 'Уменьшить масштаб шапки' }))
  expect(percent).toHaveProperty('value', '150')
  await user.click(screen.getByRole('button', { name: 'Увеличить масштаб шапки' }))
  expect(percent).toHaveProperty('value', '160')
  const turnover = screen.getByRole('columnheader', { name: 'ТО, ₽' })
  const sort = within(turnover).getByRole('button', { name: 'Сортировка · ТО, ₽' })
  for (const state of ['descending', 'ascending', 'none']) {
    await user.click(sort)
    expect(turnover.getAttribute('aria-sort')).toBe(state)
  }
  const stock = screen.getByRole('checkbox', { name: 'Остатки' })
  await user.click(stock)
  expect(screen.queryByText('FBS')).toBeNull()
  await user.click(stock)
  expect(screen.getByText('FBS')).toBeTruthy()
  await user.click(screen.getByRole('button', { name: 'Показатели · Текущая экономика' }))
  const current = () => Array.from(document.querySelectorAll('.ue1c-subhead-row th[data-column-group="current"]'),
    cell => cell.getAttribute('aria-label'))
  await user.click(screen.getByRole('button', { name: 'Ниже · Маржа на шт., ₽' }))
  expect(current()).toEqual(['ROI, %', 'Маржа на шт., ₽'])
  const margin = screen.getByRole('checkbox', { name: 'Маржа на шт., ₽' })
  await user.click(margin)
  expect(current()).toEqual(['ROI, %'])
  await user.click(screen.getByRole('checkbox', { name: 'ROI, %' }))
  expect(current()).toEqual([])
  await user.click(screen.getByRole('checkbox', { name: 'Текущая экономика' }))
  expect(current()).toEqual(['ROI, %', 'Маржа на шт., ₽'])
  await user.click(period)
  expect(screen.getByRole('option', { name: 'Свои даты', selected: true })).toBeTruthy()
  await user.click(screen.getByRole('option', { name: '7 дней' }))
  columns.focus()
  await user.keyboard('{Enter}')
  expect(screen.getByRole('textbox', { name: 'Начало периода' })).toHaveProperty('value', '27.09.2026')
  expect(screen.getByRole('textbox', { name: 'Конец периода' })).toHaveProperty('value', '03.10.2026')
  expect(screen.getByRole('button', { name: 'Применить' })).toBeTruthy()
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
it('показывает шиммер товара при незавершённом чтении каталога', async () => {
  // Given
  const response = pending()
  network(url => url.pathname === catalogPath ? response.response : undefined)

  // When
  await act(async () => open())

  // Then
  expect(within(screen.getByRole('table')).getAllByRole('status', { name: 'Загружаем товар' })).toHaveLength(3)
  expect(screen.queryByText(aName)).toBeNull()
  expect(screen.queryByRole('alert')).toBeNull()
})

// allureid: d881aca2-a567-4d18-842c-82ae20788e2f
it('показывает пустое состояние внутри таблицы при заполненном каталоге и складе', async () => {
  // Given
  network(url => url.pathname === turnoverPath ? turnovers([]) : undefined)

  // When
  open()

  // Then
  expect(await within(screen.getByRole('table')).findByRole('cell', { name: 'Ничего не найдено. Измените поиск или фильтр.' })).toBeTruthy()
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
  expect(alert.getByText(/Тестовая ошибка расчёта/)).toBeTruthy()
  expect(screen.queryByText(aName)).toBeNull()
  fail = false
  fireEvent.click(alert.getByRole('button', { name: 'Повторить' }))
  expect(screen.queryByRole('table')).toBeNull()
  expect(screen.getByRole('img', { name: 'Курьер ищет коробку на складе' })).toBeTruthy()
  await waiting.finish(calculated(calculations))
  expect(await screen.findByText(aName)).toBeTruthy()
  expect(screen.queryByRole('alert')).toBeNull()
  const paths = requests.mock.calls.map(([path]) => path)
  expect(paths.filter(path => path.startsWith(calculationPath))).toEqual(Array(2).fill(calculationPath + '?period_days=7'))
  expect(paths.filter(path => path === catalogPath || path === base + '/stock')).toHaveLength(2)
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
