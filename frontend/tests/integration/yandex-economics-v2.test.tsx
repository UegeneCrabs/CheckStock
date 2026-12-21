import { cleanup, fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, it, vi } from 'vitest'
import { a, aName, b, bName, base, calculated, calculations, calculationPath, cell, detail, inboundName, network,
  open, openCard, page, pending } from '../fixtures/yandex-economics'
import { readFileSync } from 'node:fs'
import { runInNewContext } from 'node:vm'
import type { Calculation } from '../../src/yandex-economics/api'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

const address = () => screen.getByLabelText('Текущий адрес').textContent
const choosePeriod = (value: string) => fireEvent.change(screen.getByRole('combobox', { name: 'Период экономики' }), { target: { value } })
const card = () => within(screen.getByRole('complementary', { name: /Маяк|Фонарь/ }))
const addressed = (url: URL) => url.pathname === calculationPath && url.searchParams.has('article')
const apiFailure = (status: number) => Response.json({ ok: false, error: 'Ошибка расчёта' }, { status })

// allureid: a84da4e9-765e-4b58-af9d-98f7e1c09717
it('фильтрует исходные строки по магазину, сегменту и поиску', async () => {
  // Given
  const requests = network()
  const user = userEvent.setup()
  open()
  await screen.findByText('Итого · 3')

  // When
  await user.selectOptions(screen.getByRole('combobox', { name: 'Магазин' }), 's')

  // Then
  expect(screen.getByText(aName)).toBeTruthy()
  expect(screen.getByText(inboundName)).toBeTruthy()
  expect(screen.queryByText(bName)).toBeNull()
  await user.click(screen.getByRole('button', { name: 'Товары в минус' }))
  expect(screen.getByText('Итого · 1')).toBeTruthy()
  expect(screen.queryByText(inboundName)).toBeNull()
  await user.click(screen.getByRole('button', { name: 'Новинки' }))
  expect(screen.getByText(aName)).toBeTruthy()
  const search = screen.getByRole('searchbox')
  await user.type(search, '2000000000043')
  expect(screen.getByText('Итого · 0')).toBeTruthy()
  await user.click(screen.getByRole('button', { name: 'Все', exact: true }))
  expect(screen.getByText(inboundName)).toBeTruthy()
  expect(requests.mock.calls.filter(([path]) => path.startsWith(base))).toHaveLength(3)
})

function totalsItem(article: string, values: number[], store_slug = 's'): Calculation {
  const [day_profit, expected_buyouts, day_purchase_value, margin, roi_purchase_value,
    sales_spend, sales_revenue, impression_spend, impressions_order_basis, clicks, impressions, average_daily_orders] = values
  return {
    store_slug, article, current_economics: { day_profit, expected_buyouts, day_purchase_value },
    economics_7d: { margin, roi_purchase_value },
    advertising: { sales_spend, sales_revenue, sales_drr: 1, impression_spend, impressions_order_basis,
      impressions_drr: 1, clicks, impressions, spend: sales_spend + impression_spend },
    stock: { orders_21d: average_daily_orders * 21, average_daily_orders },
  }
}

// allureid: 01daf0ae-1819-4866-9d43-f45245bc1a44
it('использует полную отфильтрованную выборку для взвешенных итогов на обеих страницах', async () => {
  // Given
  const m = totalsItem('Первый', [30, 1, 100, 30, 200, 10, 50, 10, 50, 5, 100, 1])
  const n = totalsItem('Последний', [70, 3, 900, 70, 800, 20, 100, 10, 150, 20, 150, 4])
  const fillers = Array.from({ length: 19 }, (_, index) => totalsItem('Товар ' + index, Array(12).fill(0)))
  const other = totalsItem('Другой магазин', Array(12).fill(1000), 't')
  const items = [m, ...fillers, n, other]
  network(url => {
    if (url.pathname === calculationPath) return calculated(items)
    if (url.pathname === base + '/stock') return Response.json({
      ok: true, stock: items.map(item => ({ ...item, total: item === m ? 20 : item === n ? 30 : 0, inbound: 0 })),
    })
  })

  // When
  open()
  await screen.findByText('Итого · 22')
  fireEvent.change(screen.getByRole('combobox', { name: 'Магазин' }), { target: { value: 's' } })

  // Then
  const legacy = {} as { CheckStockYandexTotals: (rows: Calculation[], legacy: boolean, split: boolean, ozon: boolean) =>
    Record<number, { value: number }> }
  const source = readFileSync('../static/economics/yandex/totals.js', 'utf8')
  runInNewContext(source, { window: legacy })
  const expected = legacy.CheckStockYandexTotals(items.slice(0, 21).map(item => ({
    ...item, stock: { ...item.stock, total: item === m ? 20 : item === n ? 30 : 0 },
  })), false, true, false)
  function check() {
    const summary = document.querySelector<HTMLTableRowElement>('.ue1c-totals-row')!
    expect(summary.cells[0].textContent).toBe('Итого · 21')
    const columns = [[3, 2], [4, 3], [6, 5], [7, 6], [9, 7], [10, 8], [11, 9], [12, 10], [24, 22]]
    for (const [column, metric] of columns) {
      expect(Number.parseFloat(summary.cells[column].textContent!.replace(',', '.'))).toBe(expected[metric].value)
    }
  }
  check()
  expect(screen.queryByText('Последний')).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Следующая страница' }))
  expect(screen.getByText('Последний', { selector: 'button' })).toBeTruthy()
  check()
})

// allureid: eab00979-d256-428f-8a14-4ccb3c357468
it('оставляет прочерк для неизвестной закупки и нулевого спроса, сохраняет частичные поставки', async () => {
  // Given
  const item = { ...calculations[0], current_economics: { day_profit: 30, day_purchase_value: null, expected_buyouts: 1 },
    economics_7d: { margin: 30, roi_purchase_value: null }, stock: { orders_21d: 0, average_daily_orders: 0 } }
  network(url => url.pathname === calculationPath ? calculated([item, calculations[2]]) : undefined)

  // When
  open()

  // Then
  const summary = (await screen.findByRole('row', { name: /Итого · 2/ })) as HTMLTableRowElement
  expect(summary.cells[4]?.textContent).toBe('—')
  expect(summary.cells[7]?.textContent).toBe('—')
  expect(cell('Итого · 2', 'Хватит, дней')).toBe('—')
  expect(cell('Итого · 2', 'В пути на склады FBO')).toBe('≥ 5')
})

// allureid: 15ff6793-d752-48ad-802e-59f8c465b595
it('показывает предметный отказ без перехода на другую страницу', async () => {
  // Given
  network(url => url.pathname === base + '/stock' ? apiFailure(403) : undefined)

  // When
  open(page + '#details')

  // Then
  expect((await screen.findByRole('alert')).textContent).toContain('Нет доступа')
  expect(address()).toBe(page + '#details')
})

function periodData(url: URL) {
  const days = Number(url.searchParams.get('period_days') ?? 7)
  return calculated([{ ...calculations[0], current_economics: { margin: days } }], url.searchParams)
}

// allureid: 1654a8e8-8a2b-423d-9338-420a19d107d0
it('восстанавливает выбранный период в истории без повторного чтения каталога и склада', async () => {
  // Given
  const requests = network(url => url.pathname === calculationPath ? periodData(url) : undefined)
  open(page + '?tag=a%2Bb&tag=c#details')
  await screen.findByText(aName)

  // When
  for (const period of ['14', '30', '7']) {
    choosePeriod(period)
    await screen.findByRole('columnheader', { name: 'Экономика за ' + period + ' дней' })
    expect(address()).toBe(page + '?tag=a%2Bb&tag=c&period_days=' + period + '#details')
  }
  fireEvent.click(screen.getByRole('button', { name: 'Назад' }))

  // Then
  expect(await screen.findByRole('columnheader', { name: 'Экономика за 30 дней' })).toBeTruthy()
  expect(cell('Маяк', 'Маржа на шт., ₽')).toMatch(/^30,00\s₽$/)
  fireEvent.click(screen.getByRole('button', { name: 'Вперёд' }))
  expect(await screen.findByRole('columnheader', { name: 'Экономика за 7 дней' })).toBeTruthy()
  expect(requests.mock.calls.filter(([path]) => path === base || path === base + '/stock')).toHaveLength(2)
})

// allureid: 3671bf27-7b7e-4eb2-b1eb-4b5a5d854bed
it('применяет обе собственные даты после подтверждения и удаляет их при выборе пресета', async () => {
  // Given
  const requests = network()
  open()
  await screen.findByText(aName)

  // When
  choosePeriod('custom')
  fireEvent.change(screen.getByLabelText('Начало периода'), { target: { value: '01.10.2026' } })
  expect(screen.getByRole('button', { name: 'Применить' })).toHaveProperty('disabled', true)
  fireEvent.change(screen.getByLabelText('Конец периода'), { target: { value: '03.10.2026' } })

  // Then
  expect(address()).toBe(page)
  expect(requests.mock.calls.filter(([path]) => path.startsWith(calculationPath))).toHaveLength(1)
  fireEvent.click(screen.getByRole('button', { name: 'Применить' }))
  await screen.findByRole('columnheader', { name: 'Экономика 2026-10-01 — 2026-10-03' })
  expect(address()).toBe(page + '?date_from=2026-10-01&date_to=2026-10-03')
  choosePeriod('14')
  await screen.findByRole('columnheader', { name: 'Экономика за 14 дней' })
  expect(address()).toBe(page + '?period_days=14')
})

// allureid: 8fc37461-c9b9-4d69-b98c-494b3828c0c5
it('сохраняет свежий пакетный расчёт после запоздалого ответа', async () => {
  // Given
  const old = pending()
  const requests = network(url => url.pathname === calculationPath
    ? url.searchParams.get('period_days') === '14' ? old.response : periodData(url) : undefined)
  open()
  await screen.findByText(aName)

  // When
  choosePeriod('14')
  await waitFor(() => expect(requests.mock.calls.some(([path]) => path.endsWith('period_days=14'))).toBe(true))
  choosePeriod('30')
  await screen.findByRole('columnheader', { name: 'Экономика за 30 дней' })
  await old.finish(calculated([b], new URLSearchParams('period_days=14')))

  // Then
  expect(address()).toBe(page + '?period_days=30')
  expect(screen.queryByText(bName)).toBeNull()
  expect(cell('Маяк', 'Маржа на шт., ₽')).toMatch(/^30,00\s₽$/)
  expect(requests.mock.calls.find(([path]) => path.endsWith('period_days=14'))?.[1]?.signal?.aborted).toBe(true)
})

// allureid: b1b51f80-fb4e-4524-8be9-4a61135f46b5
it('обновляет открытую карточку при изменении периода и игнорирует прежний расчёт', async () => {
  // Given
  const old = pending()
  network(url => {
    if (addressed(url)) return url.searchParams.get('period_days') === '7' ? old.response :
      calculated([{ ...a, ym_economics: detail(700) }], url.searchParams)
  })
  open()
  await openCard()

  // When
  choosePeriod('30')
  expect(await card().findByRole('textbox', { name: 'Закупочная стоимость' })).toHaveProperty('value', '700')
  await old.finish(calculated([{ ...a, ym_economics: detail(500) }]))

  // Then
  expect(card().getByRole('textbox', { name: 'Закупочная стоимость' })).toHaveProperty('value', '700')
  expect(screen.getByRole('columnheader', { name: 'Экономика за 30 дней' })).toBeTruthy()
})

// allureid: bf2c7b89-12fa-45e8-b33b-7c3717ac6ba9
it('игнорирует поздний результат другого кабинета при совпадающем артикуле', async () => {
  // Given
  const old = pending()
  network(url => addressed(url) && url.searchParams.get('store') === 's' ? old.response : undefined)
  open()

  // When
  await openCard()
  await openCard(bName)
  await card().findByRole('textbox', { name: 'Закупочная стоимость' })
  await old.finish(calculated([{ ...a, ym_economics: detail(500) }]))

  // Then
  expect(card().getByRole('heading', { name: bName })).toBeTruthy()
  expect(card().getByRole('textbox', { name: 'Закупочная стоимость' })).toHaveProperty('value', '800')
})

// allureid: 7184d87b-cebb-428d-b30b-cf90be72de86
it('закрывает ожидающую карточку, отменяет чтение и возвращает фокус', async () => {
  // Given
  const old = pending()
  const requests = network(url => addressed(url) ? old.response : undefined)
  open()
  const trigger = await openCard()

  // When
  fireEvent.keyDown(document, { key: 'Escape' })
  await old.finish(calculated([{ ...a, ym_economics: detail() }]))

  // Then
  expect(screen.queryByRole('complementary')).toBeNull()
  expect(document.activeElement).toBe(trigger)
  expect(requests.mock.calls.find(([path]) => path.includes('&article='))?.[1]?.signal?.aborted).toBe(true)
})

// allureid: 334c475d-c72c-4c96-8af9-53ba16ccd023
it('показывает параметры при пустой истории', async () => {
  // Given
  network(url => addressed(url) ? calculated([{ ...a, ym_economics: { ...detail(), history: [] } }]) : undefined)
  open()

  // When
  await openCard()

  // Then
  expect(await card().findByText('Нет данных истории за выбранный период.')).toBeTruthy()
  expect(card().getByRole('textbox', { name: 'Закупочная стоимость' })).toHaveProperty('value', '500')
  fireEvent.click(card().getByRole('tab', { name: 'Параметры 1С' }))
  expect(card().getByText('Параметры расчёта')).toBeTruthy()
})

// allureid: c99a7a59-af0a-4c0d-b032-bec944944cc9
it('сохраняет нулевую точку и разрывы рядов при неполной истории', async () => {
  // Given
  const history = [
    { day: '2026-10-01', orders_count: 4, expected_buyouts: 2, advertising_spend: 10, profit: 20 },
    { day: '2026-10-02', orders_count: 0, expected_buyouts: null, advertising_spend: 0, profit: null, complete: false },
    { day: '2026-10-03', orders_count: 6, expected_buyouts: 3, advertising_spend: null, profit: 45 },
  ]
  network(url => addressed(url) ? calculated([{ ...a, ym_economics: { ...detail(), history } }], url.searchParams) : undefined)
  open(page + '?date_from=2026-10-01&date_to=2026-10-03')

  // When
  await openCard()
  const chart = await card().findByRole('group', { name: 'Динамика: 01.10.2026 — 03.10.2026' })

  // Then
  const zero = within(chart).getByLabelText('02.10.2026 · Заказы: 0')
  expect(zero.getAttribute('tabindex')).toBe('0')
  expect(chart.querySelector('path.is-margin')?.getAttribute('d')).not.toContain('L')
  expect(within(chart).queryByLabelText(/03.10.2026 · Реклама/)).toBeNull()
  fireEvent.click(card().getByText('История по дням'))
  const row = card().getByRole('row', { name: /2026-10-02/ })
  expect(within(row).getAllByRole('cell').map(cell => cell.textContent)).toEqual(['0', '—', '0,00 ₽', '—'])
  expect(row.textContent).toContain('неполные данные')
})

// allureid: ead88566-8fb3-4ce5-ae36-6e871c449c8d
it('повторяет только адресное чтение после сбоя карточки', async () => {
  // Given
  let fail = true
  const requests = network(url => addressed(url) && fail ? apiFailure(500) : undefined)
  open()

  // When
  await openCard()
  expect((await card().findByRole('alert')).textContent).toContain('Не удалось загрузить карточку')
  expect(screen.getByText('Итого · 3')).toBeTruthy()
  fail = false
  fireEvent.click(card().getByRole('button', { name: 'Повторить' }))

  // Then
  expect(await card().findByText('История по дням')).toBeTruthy()
  expect(requests.mock.calls.filter(([path]) => path.includes('&article='))).toHaveLength(2)
  expect(requests.mock.calls.filter(([path]) => path === base)).toHaveLength(1)
})

// allureid: f50e03af-5742-4aab-9cda-5916c861c013
it('сообщает об исчезнувшем товаре и сохраняет таблицу', async () => {
  // Given
  network(url => addressed(url) ? apiFailure(404) : undefined)
  open()

  // When
  await openCard()

  // Then
  expect((await card().findByRole('alert')).textContent).toBe('Товар не найден.')
  expect(card().queryByRole('button', { name: 'Повторить' })).toBeNull()
  expect(screen.getByText('Итого · 3')).toBeTruthy()
})

// allureid: 06b4f36d-4d3c-4ada-b726-199d52ff78b6
it('отменяет адресное чтение при уходе со страницы', async () => {
  // Given
  const old = pending()
  const requests = network(url => addressed(url) ? old.response : undefined)
  open()
  await openCard()

  // When
  fireEvent.click(screen.getByRole('button', { name: 'Другой раздел' }))
  await old.finish(apiFailure(500))

  // Then
  expect(screen.getByRole('heading', { name: 'Другой раздел' })).toBeTruthy()
  expect(screen.queryByRole('complementary')).toBeNull()
  expect(screen.queryByRole('alert')).toBeNull()
  expect(requests.mock.calls.find(([path]) => path.includes('&article='))?.[1]?.signal?.aborted).toBe(true)
})
