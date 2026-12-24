import { checkRange, choosePeriod } from '../fixtures/period'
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
const card = () => within(screen.getByRole('complementary', { name: /Маяк|Фонарь/ }))
const addressed = (url: URL) => url.pathname === calculationPath && url.searchParams.has('article')
const apiFailure = (status: number) => Response.json({ ok: false, error: 'Ошибка расчёта' }, { status })

const customPage = page + '?date_from=2026-10-01&date_to=2026-10-03'
const fullCoverage = { complete: true, days: 7, expected_days: 7, missing_parameters: {}, unavailable_dates: [] }

function metric(group: string, index: number, rowName = /Маяк/) {
  const row = screen.getByRole('row', { name: rowName })
  return row.querySelectorAll(`[data-column-group="${group}"]`)[index]
}

function showCalculation(item: Calculation, target = page) {
  network(url => url.pathname === calculationPath ? calculated([item], url.searchParams) : undefined)
  open(target)
  return screen.findByRole('button', { name: aName })
}

// allureid: acecaf75-0ba9-4e5f-92d2-663ffcf5d881
it('восстанавливает причины неполной маржи и ROI из одного покрытия за период', async () => {
  // Given
  const economics = { margin: 150, roi: 15, turnover: 1200, turnover_coverage: { complete: true }, coverage: {
    complete: false, days: 2, expected_days: 3,
    missing_parameters: { '2026-10-02': ['fulfillment_cost'], '2026-10-03': ['snapshot'] },
    unavailable_dates: ['2026-10-03'],
  } }

  // When
  await showCalculation({ ...a, economics_7d: economics, stock: { days: 20, coverage: { complete: true } },
    advertising: { drr: 10, drr_coverage: { complete: true }, coverage: { complete: true } } }, customPage)

  // Then
  for (const [index, value] of [[1, '150,00 ₽'], [2, '15%']] as const) {
    const cell = metric('actual', index)
    expect(cell.textContent).toBe(value)
    expect(cell.classList.contains('ue1c-partial-cell')).toBe(true)
    expect(cell.getAttribute('title')?.split('\n')).toEqual([
      'Не учтены / неизвестны: фулфилмент за 2026-10-02',
      'Не учтены / неизвестны: дневной снимок параметров за 2026-10-03',
      'В сумму не вошли дни без основы расчёта: 2026-10-03',
    ])
  }
  for (const [group, index, value] of [['actual', 0, '1 200,00 ₽'], ['advertising', 0, '10%'], ['stock', 4, '20']] as const) {
    const cell = metric(group, index)
    expect(cell.textContent).toBe(value)
    expect(cell.hasAttribute('title')).toBe(false)
  }
})

// allureid: 6f6ae404-d2f2-4a31-b3ff-905cf4462052
it('показывает незнакомый код причины с датой', async () => {
  // Given
  const economics = { margin: 120, roi: 12, coverage: { complete: false, days: 3, expected_days: 3,
    missing_parameters: { '2026-10-02': ['future_fee'] }, unavailable_dates: [] } }

  // When
  await showCalculation({ ...a, economics_7d: economics }, customPage)

  // Then
  expect(metric('actual', 1).textContent).toBe('120,00 ₽')
  expect(metric('actual', 2).textContent).toBe('12%')
  expect(metric('actual', 2).getAttribute('title') ?? '').toMatch(/^Не учтены \/ неизвестны: .*future_fee.*2026-10-02$/)
})

// allureid: 29829ff6-2a86-4df0-ab65-da16efcf57a4
it('показывает разные причины текущей маржи и ROI', async () => {
  // Given
  const current = { complete: false, margin: 120, roi: null, day_profit: 120, expected_buyouts: 1,
    day_purchase_value: null, issues: {
      margin: ['Не учтены / неизвестны: фулфилмент'], roi: ['Не учтены / неизвестны: закупочная цена'],
    } }
  const economics = { margin: 150, roi: 15, coverage: fullCoverage }
  const roiWithoutBuyouts = 'Сегодня нет выкупленных товаров: ROI для расхода на рекламу не определяется.'
  network(url => url.pathname === calculationPath ? calculated([
    { ...a, current_economics: current, economics_7d: economics },
    { ...b, current_economics: { complete: true, margin: -30, roi: null, issues: { margin: [], roi: [roiWithoutBuyouts] } } },
  ]) : undefined)

  // When
  open()
  await screen.findByRole('button', { name: aName })

  // Then
  expect(metric('current', 0).textContent).toBe('120,00 ₽')
  expect(metric('current', 1).textContent).toBe('—')
  expect(metric('current', 0).getAttribute('title')).toBe(current.issues.margin[0])
  expect(metric('current', 1).getAttribute('title')).toBe(current.issues.roi[0])
  expect(metric('actual', 2).hasAttribute('title')).toBe(false)
  expect(metric('current', 0, /Фонарь/).hasAttribute('title')).toBe(false)
  expect(metric('current', 1, /Фонарь/).getAttribute('title')).toBe(roiWithoutBuyouts)
})

// allureid: 2d7abc38-4578-479f-9c55-80a2b765e6dd
it('показывает прибыль в строке и итогах при неизвестной базе ROI периода', async () => {
  // Given
  const economics = { margin: 90, profit: 90, roi: null, roi_purchase_value: null, coverage: {
    complete: false, days: 3, expected_days: 3,
    missing_parameters: { '2026-10-02': ['purchase_price'] }, unavailable_dates: [],
  } }

  // When
  await showCalculation({ ...a, economics_7d: economics }, customPage)

  // Then
  for (const row of [/Маяк/, /Итого · 1/]) {
    expect(metric('actual', 1, row).textContent).toBe('90,00 ₽')
    expect(metric('actual', 2, row).textContent).toBe('—')
  }
  expect(metric('actual', 2).getAttribute('title') ?? '').toContain('закупочная цена за 2026-10-02')
})

// allureid: 0c96cc3b-a7a9-4053-a11e-42a246885228
it('показывает маржу и ROI с полным покрытием без предупреждения', async () => {
  // Given
  const economics = { margin: 150, roi: 15, coverage: fullCoverage }

  // When
  await showCalculation({ ...a, economics_7d: economics })

  // Then
  expect(metric('actual', 1).textContent).toBe('150,00 ₽')
  expect(metric('actual', 2).textContent).toBe('15%')
  expect(metric('actual', 1).hasAttribute('title')).toBe(false)
  expect(metric('actual', 2).hasAttribute('title')).toBe(false)
})

const observedPrices = {
  seller_price: 1000, buyer_price: 870, pay_price: 820, seller_fresh: true, buyer_estimated: false, pay_estimated: false,
}

const priceCases = [
  // allureid: f0017ff1-5fb2-46cb-9782-dabd3720872c
  { name: 'показывает подписи актуальных наблюдений', prices: observedPrices,
    sources: ['API: цена продавца', 'Витрина: цена с СПП', 'Витрина: цена с Пэй'], values: ['1 000', '870', '820'] },
  // allureid: ec1ff247-1031-4af6-b602-76de5f1d44af
  { name: 'показывает подпись последней цены продавца без времени наблюдения',
    prices: { ...observedPrices, seller_price: 990, seller_fresh: false, seller_checked_at: null },
    sources: ['Последняя цена продавца из API', 'Витрина: цена с СПП', 'Витрина: цена с Пэй'], values: ['990', '870', '820'] },
  // allureid: c30fadbc-6d71-4408-b8ec-5cb264adee65
  { name: 'помечает оценку цены покупателя и сохраняет наблюдение Пэй',
    prices: { ...observedPrices, buyer_estimated: true },
    sources: ['API: цена продавца', 'Расчётная: по последнему СПП', 'Витрина: цена с Пэй'], values: ['1 000', '870', '820'] },
  // allureid: f94c9aef-e198-458c-9484-7d94b14d406f
  { name: 'показывает причину отсутствия цен',
    prices: { ...observedPrices, seller_price: null, buyer_price: null, pay_price: null, seller_fresh: false },
    sources: Array<string>(3).fill('Нет цены или сохранённой скидки'), values: ['—', '—', '—'] },
  // allureid: ba71624a-0dbf-408c-8202-6083d543821c
  { name: 'помечает оценку Пэй и сохраняет наблюдение цены покупателя',
    prices: { ...observedPrices, pay_price: 810, pay_estimated: true },
    sources: ['API: цена продавца', 'Витрина: цена с СПП', 'Расчётная: по последней скидке Пэй'], values: ['1 000', '870', '810'] },
]

it.each(priceCases)('$name', async ({ prices, sources, values }) => {
  // Given
  const item = { ...a, price: { current: prices.seller_price, with_spp: prices.buyer_price, with_wallet: prices.pay_price },
    price_check: prices }
  network(url => {
    if (url.pathname === base && prices.buyer_estimated) {
      return Response.json({ ok: true, products: [{ ...a, name: aName, price_check: { buyer_price: 910 } }] })
    }
    if (url.pathname !== calculationPath) return undefined
    return calculated([addressed(url) ? { ...item, ym_economics: { ...detail(), calculator_values: prices } } : item])
  })

  // When
  open()
  await openCard()

  // Then
  const buyer = screen.queryByTitle('Цена покупателя')
  if (prices.buyer_price === null) expect(buyer).toBeNull()
  else expect(buyer?.textContent).toBe(`870,00 ₽${prices.buyer_estimated ? ' · оценка' : ''}`)
  const labels = ['Цена без СПП', 'Цена с СПП', 'Цена с картой Пэй']
  for (const [index, label] of labels.entries()) {
    const field = await card().findByRole('textbox', { name: label })
    expect(field).toHaveProperty('value', values[index])
    expect(field).toBe(card().getByRole('textbox', { name: label, description: sources[index] }))
  }
})

// allureid: 4c4e20b1-a843-4c84-b20c-80cd786126d3
it('сохраняет общий диапазон, адресную историю и отдельные окна спроса и выкупа', async () => {
  // Given
  const period = '2026-10-01 — 2026-10-03'
  const gap = 'Не учтены / неизвестны: дневной снимок параметров за 2026-10-02'
  const economics = { margin: 90, coverage: { complete: false, days: 2, expected_days: 3,
    missing_parameters: { '2026-10-02': ['snapshot'] }, unavailable_dates: ['2026-10-02'] } }
  const stock = { days: 20, period_days: 21, orders_21d: 10 }
  const requests = network(url => {
    if (url.pathname !== calculationPath) return undefined
    if (!addressed(url)) return calculated([{ ...a, economics_7d: economics, stock }], url.searchParams)
    const advertising = { buyout_percent: 70, buyout_period_from: '2026-09-04', buyout_period_to: '2026-10-03' }
    const history = [
      { day: '2026-10-01', profit: 0 },
      { day: '2026-10-02', profit: null, complete: false, messages: [gap] },
      { day: '2026-10-03', profit: 90 },
    ]
    return calculated([{ ...a, advertising, economics_7d: { margin: 90, margin_coverage: { complete: false, days: 2 } },
      ym_economics: { ...detail(), values: { buyout_percent: 70 }, history } }], url.searchParams)
  })

  // When
  open(customPage)
  await openCard()

  // Then
  expect(screen.getByRole('columnheader', { name: 'Экономика ' + period })).toBeTruthy()
  expect(screen.getByRole('columnheader', { name: 'Реклама ' + period })).toBeTruthy()
  expect(metric('stock', 4).textContent).toBe('20')
  expect(await card().findByRole('group', { name: 'Динамика: 01.10.2026 — 03.10.2026' })).toBeTruthy()
  fireEvent.click(card().getByText('История по дням'))
  const zero = card().getByRole('row', { name: /2026-10-01/ })
  expect(within(zero).getAllByRole('cell').at(-1)?.textContent).toBe('0,00 ₽')
  const missing = card().getByRole('row', { name: /2026-10-02/ })
  expect(within(missing).getAllByRole('cell').at(-1)?.textContent).toBe('—')
  expect(within(missing).getByTitle(gap)).toBeTruthy()
  fireEvent.click(card().getByRole('tab', { name: 'Параметры 1С' }))
  expect(card().getByText(period)).toBeTruthy()
  expect(card().getByText('2 / 3')).toBeTruthy()
  expect(card().getByText('70%')).toBeTruthy()
  const paths = requests.mock.calls.map(([path]) => new URL(path, 'https://ui.example.test'))
  const [request] = paths.filter(addressed)
  expect(Object.fromEntries(request.searchParams)).toEqual({ date_from: '2026-10-01', date_to: '2026-10-03',
    store: a.store_slug, article: a.article })
  expect(paths.filter(url => [base, base + '/stock'].includes(url.pathname))).toHaveLength(2)
})

// allureid: 9f2f97c3-6050-46ac-b669-d5294ac719c1
it('повторяет только склад и использует полученный расчёт', async () => {
  // Given
  let stockAttempts = 0
  const economics = { margin: 150, roi: 15, coverage: fullCoverage }
  const requests = network(url => {
    if (url.pathname === base + '/stock' && ++stockAttempts === 1) return apiFailure(500)
    if (url.pathname === calculationPath) return calculated([{ ...a, economics_7d: economics }])
  })

  // When
  open()
  const alert = within(await screen.findByRole('alert'))
  fireEvent.click(alert.getByRole('button', { name: 'Повторить' }))

  // Then
  expect(await screen.findByText(aName)).toBeTruthy()
  expect(cell('Маяк', 'Доступно к продаже')).toBe('9')
  expect(metric('actual', 1).textContent).toBe('150,00 ₽')
  expect(screen.queryByRole('alert')).toBeNull()
  const paths = requests.mock.calls.map(([path]) => path.split('?')[0])
  expect(paths.filter(path => path === base)).toHaveLength(1)
  expect(paths.filter(path => path === calculationPath)).toHaveLength(1)
  expect(paths.filter(path => path === base + '/stock')).toHaveLength(2)
})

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
  const initial = page + '?period_days=14&tag=a%2Bb&tag=#details'
  open(initial)
  await screen.findByText(aName)
  const start = screen.getByRole('textbox', { name: 'Начало периода' })
  const end = screen.getByRole('textbox', { name: 'Конец периода' })
  const apply = screen.getByRole('button', { name: 'Применить' })
  expect(end).toHaveProperty('value', '03.10.2026')

  // When
  choosePeriod('custom')
  fireEvent.change(end, { target: { value: '' } })
  fireEvent.change(start, { target: { value: '01.10.2026' } })
  expect(apply).toHaveProperty('disabled', true)
  fireEvent.change(end, { target: { value: '03.10.2026' } })

  // Then
  expect(address()).toBe(initial)
  const calls = () => requests.mock.calls.filter(([path]) => path.startsWith(calculationPath))
  expect(calls()).toHaveLength(1)
  fireEvent.click(apply)
  const custom = page + '?tag=a%2Bb&tag=&date_from=2026-10-01&date_to=2026-10-03#details'
  await screen.findByRole('columnheader', { name: 'Экономика 2026-10-01 — 2026-10-03' })
  expect(address()).toBe(custom)
  expect(calls().at(-1)?.[0]).toBe(calculationPath + '?date_from=2026-10-01&date_to=2026-10-03')
  choosePeriod('30')
  await screen.findByRole('columnheader', { name: 'Экономика за 30 дней' })
  const preset = page + '?tag=a%2Bb&tag=&period_days=30#details'
  expect(address()).toBe(preset)
  fireEvent.click(screen.getByRole('button', { name: 'Назад' }))
  await screen.findByRole('columnheader', { name: 'Экономика 2026-10-01 — 2026-10-03' })
  expect(address()).toBe(custom)
  expect(screen.getByLabelText('Начало периода')).toHaveProperty('value', '01.10.2026')
  fireEvent.click(screen.getByRole('button', { name: 'Вперёд' }))
  await screen.findByRole('columnheader', { name: 'Экономика за 30 дней' })
  expect(address()).toBe(preset)
  expect(screen.getByLabelText('Конец периода')).toHaveProperty('value', '03.10.2026')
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

function delayedPeriod() {
  const delayed = pending()
  const calls = network(url => url.pathname === calculationPath ? delayed.response : undefined)
  open()
  const queries = () => calls.mock.calls.filter(([path]) => path.startsWith(calculationPath)).map(([path]) => path.split('?')[1])
  async function ready() {
    await delayed.finish(Response.json({ ok: true, calculations: [calculations[0]], period_days: 7, period_mode: 'preset',
      period_from: '2026-12-11', period_to: '2026-12-17', last_complete_day: '2026-12-17' }))
    await screen.findByDisplayValue('17.12.2026')
  }
  return { queries, ready }
}

// allureid: 5f5e25a9-292e-4148-8823-7c3c3fc18d51
it('заполняет видимые даты семи дней из первого ответа', async () => {
  // Given
  const { queries, ready } = delayedPeriod()
  const start = await screen.findByRole('textbox', { name: 'Начало периода' })
  const end = screen.getByRole('textbox', { name: 'Конец периода' })
  expect(start).toHaveProperty('value', '')
  expect(end).toHaveProperty('value', '')
  expect(screen.getByRole('combobox', { name: 'Период экономики' }).textContent).toBe('7 дней')

  // When
  await ready()

  // Then
  expect(start).toHaveProperty('value', '11.12.2026')
  expect(end).toHaveProperty('value', '17.12.2026')
  expect(queries()).toEqual(['period_days=7'])
})

it.each([
  // allureid: 62c538e4-52cf-42e4-8086-bbe47494e0bb
  ['', '17.12.2026', 'начал'],
  // allureid: f1875c46-c2b5-49b9-83f3-8c6d42112d04
  ['09.12.2026', '', 'конец'],
  // allureid: a484c675-f04a-4323-9fc5-416b25cf78b4
  ['29.02.2025', '01.03.2025', 'дат'],
  // allureid: 4a77fe67-d2ed-443a-9e62-d8facd250b58
  ['16.12.2026', '15.12.2026', 'позже'],
  // allureid: 17db1545-c203-4a5a-bab5-10cf032f58a6
  ['31.12.2023', '31.12.2024', '366'],
  // allureid: c8305102-5f9b-4d0f-8ebb-61bdf042c367
  ['09.12.2026', '18.12.2026', '17.12.2026'],
  // allureid: 8cc83772-f4d9-4357-a434-f00ddaf2e526
  ['01.01.2024', '31.12.2024', ''],
  // allureid: 6e314d1a-d1d9-41dd-8f21-799c8affc3a7
  ['17.12.2026', '17.12.2026', ''],
])('проверяет диапазон %s — %s перед отправкой', async (from, to, error) => {
  await checkRange(delayedPeriod(), from, to, error)
})
