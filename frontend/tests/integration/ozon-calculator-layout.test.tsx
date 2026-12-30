import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { userEvent } from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { useState } from 'react'
import '../../../static/economics/ozon/history-bars.js'
import { Calculator } from '../../src/ozon/Calculator'
import type { Detail } from '../../src/ozon/api'
import type { Calculation } from '../../src/ozon/calculation'
import { ProductDrawer } from '../../src/ozon/ProductDrawer'
import { resetOzon } from '../../src/ozon/store'
import { requestPath } from '../fixtures/request-path'
import { card, storageApi } from '../fixtures/ozon-storage.mjs'

const product = {
  ...storageApi().product, ...card, article: 'A-17', store_slug: 'GOGOL',
  price: {base_price: {amount: 1000}, seller_price: {amount: 900}, black_price: {amount: 810}, green_price: {amount: 729}},
  details: {purchase_cost: 400, fulfillment_cost: 35},
  calculator: {buyout_percent: 80, total_drr: 8, clicks: {drr: 3}, orders: {drr: 5}},
  current_economics: {margin: 120, roi: 30},
} as Detail

const dialogs = HTMLDialogElement.prototype
const originalDialog = Object.getOwnPropertyDescriptors(dialogs)
beforeEach(() => {
  dialogs.show = dialogs.showModal = function () {this.open = true}
  dialogs.close = function () {this.open = false}
})
afterEach(() => {
  cleanup()
  resetOzon()
  localStorage.removeItem('checkstock.unit-economics-ozon.chart.1')
  for (const key of ['show', 'showModal', 'close'] as const) {
    if (originalDialog[key]) Object.defineProperty(dialogs, key, originalDialog[key])
    else Reflect.deleteProperty(dialogs, key)
  }
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

// allureid: cb3a180c-47e3-4c38-b6f2-a78642eab2bb
test('карточка выбранного товара показывает серверные цены, расходы, итоги и вкладки', async () => {
  // Given
  const reads = mockDrawer()
  const user = userEvent.setup()

  // When
  showDrawer()
  const toggle = await screen.findByRole('switch', {name: 'Подробный расчёт'})
  await screen.findByRole('button', {name: /Подставить целевую цену/})

  // Then
  expect(reads[0]).toBe('GET ?period_days=7&stock=all&store=GOGOL&article=A-17')
  expect(screen.getByRole('heading', {name: product.name})).toBeTruthy()
  expect(screen.getAllByRole('tab').map(tab => tab.textContent)).toEqual([
    'Экономика', 'Акции', 'Параметры', 'История', 'Связанные товары',
  ])
  expect(screen.queryByRole('separator', {name: 'Ширина карточки'})).toBeNull()
  expect(screen.queryByRole('button', {name: /Переместить/})).toBeNull()
  expect([/Цена поставщика/, /Цена с учётом акции/, /Цена с СПП/, /Цена с Кошельком/].map(name => field(name).value))
    .toEqual(['1000', '900', '810', '729'])
  expect(screen.getByText('Минимальная цена Ozon')).toBeTruthy()
  expect(['Закупка', 'ФФ', 'Общий ДРР %', 'Выкуп, %'].map(name => field(name).value)).toEqual(['400', '35', '8', '80'])
  expect(Array.from(screen.getByRole('complementary').children, item => item.textContent)).toEqual([
    'Чистая прибыль на штуку120 ₽—', 'ROI30%', 'Целевая цена760 ₽',
  ])
  for (const label of ['Пересчитать', 'Цена без убытка', 'Сохранить цену', 'Подобрать', 'Сбросить']) {
    expect(screen.getByRole('button', {name: label})).toBeTruthy()
  }
  expect(screen.getByText('Журнал изменения цен')).toBeTruthy()

  await user.click(toggle)
  expect(screen.getByRole('group', {name: 'Подробные расходы'})).toBeTruthy()
  for (const name of ['СПП, %', 'Кошелёк, %', 'Комиссия Ozon, ₽', 'НДС, %', 'Расходы за клики · ДРР']) {
    expect(field(name)).toBeTruthy()
  }
  expect(screen.getByRole('combobox', {name: 'Категория Ozon'})).toBeTruthy()
  expect(screen.getByRole('button', {name: 'Подробная логистика FBO'})).toBeTruthy()
  await user.click(toggle)
  expect(screen.queryByRole('group', {name: 'Подробные расходы'})).toBeNull()
  expect(field('Закупка').value).toBe('400')
  expect(field(/Цена с Кошельком/).value).toBe('729')
})

function mockDrawer(respond?: (url: URL) => Promise<Response> | Response | undefined) {
  const reads: string[] = []
  vi.stubGlobal('fetch', async (input: string, options?: RequestInit) => {
    const path = requestPath(input)
    const url = new URL(path, 'http://localhost')
    reads.push((options?.method ?? 'GET') + ' ' + path.split('/ozon')[1])
    const result = respond?.(url)
    if (result) return result
    if (url.pathname.endsWith('/ozon')) return Response.json({product})
    if (url.pathname.endsWith('/reports/target-price')) return Response.json({
      rows: [{article: 'A-17', store_slug: 'GOGOL', target_price: 760}],
    })
    if (url.pathname.endsWith('/promotions/entry')) return Response.json({items: []})
    return historyFixture.fetch(path)
  })
  return reads
}

// allureid: e90d532e-ae6a-457d-a699-6a30e1b19e28
test('акции загружаются по выбору вкладки и повторяются для того же товара после 502', async () => {
  // Given
  let fail!: (response: Response) => void
  const reads = mockDrawer(url => {
    if (!url.pathname.endsWith('/promotions')) return
    if (!fail) return new Promise<Response>(resolve => {fail = resolve})
    return Response.json({complete: true, checked_at: '2026-12-29T10:00:00Z', items: [{
      action: {id: 1, title: 'Весна', date_start: null, date_end: null, freeze_date: null},
      status: 'candidate', product: {action_price: {amount: 870, currency: 'RUB'}},
    }]})
  })
  showDrawer()
  await screen.findByRole('switch')
  expect(reads.some(path => path.includes('/promotions'))).toBe(false)

  // When
  fireEvent.click(screen.getByRole('tab', {name: 'Акции'}))
  expect(screen.getByLabelText('Загружаем акции Ozon')).toBeTruthy()
  await act(async () => fail(Response.json({}, {status: 502})))
  expect(screen.getByRole('alert')).toBeTruthy()
  fireEvent.click(screen.getByRole('button', {name: 'Повторить'}))
  fireEvent.click(await screen.findByRole('button', {name: 'Весна'}))

  // Then
  expect(screen.getByText('870 ₽')).toBeTruthy()
  expect(field('Цена акции').value).toBe('870')
  expect(reads.filter(path => path.includes('/promotions?'))).toEqual(Array(2).fill('GET /promotions?store=GOGOL&article=A-17'))
  expect(reads.every(path => path.startsWith('GET '))).toBe(true)
})

// allureid: f814ffe2-d62a-4d87-809a-76bb015f08ac
test('переход к связанному товару сохраняет кабинет и период, обновляет параметры', async () => {
  // Given
  const other = {...product, article: 'B-18', name: 'Товар B', details: {...product.details, purchase_cost: 510}}
  const reads = mockDrawer(url => {
    if (url.pathname.endsWith('/related')) return Response.json({complete: true, items: [other]})
    if (url.pathname.endsWith('/ozon') && url.searchParams.get('article') === other.article) return Response.json({product: other})
  })
  function Catalog() {
    const [article, setArticle] = useState(product.article)
    const selected = [product, other].find(item => item.article === article)!
    return <ProductDrawer key={article} product={selected} period="period_days=7" userId={1} onClose={vi.fn()} openProduct={setArticle} />
  }
  render(<Catalog />)
  await screen.findByRole('switch')
  const parameters = () => fireEvent.click(screen.getByRole('tab', {name: 'Параметры'}))
  parameters()
  expect(screen.getByText('Себестоимость').nextElementSibling?.textContent).toBe('400')
  expect(reads.some(path => path.includes('/related'))).toBe(false)

  // When
  fireEvent.click(screen.getByRole('tab', {name: 'Связанные товары'}))
  fireEvent.click(await screen.findByRole('button', {name: other.name}))
  await screen.findByRole('switch')
  parameters()

  // Then
  expect(screen.getByRole('heading', {name: other.name})).toBeTruthy()
  expect(screen.getByText('Себестоимость').nextElementSibling?.textContent).toBe('510')
  expect(reads.filter(path => path.includes('/related'))).toEqual(['GET /related?store=GOGOL&article=A-17'])
  expect(reads).toContain('GET ?period_days=7&stock=all&store=GOGOL&article=B-18')
})

// allureid: 0e7e2e2f-e9e1-47d6-83d2-0cb8078dffca
test('экономика и история сохраняют один график и выбранный период без повторного чтения', async () => {
  // Given
  const days = ['2026-12-19', '2026-12-20'].map(date => ({date, orders_count: 2, partial_fields: [], stale_fields: []}))
  const reads = mockDrawer(url => {
    if (!url.pathname.endsWith('/history')) return
    const visible = url.searchParams.get('days') === '7' ? days.slice(1) : days
    return Response.json({today: days[1].date, period_from: visible[0].date, period_to: days[1].date, days: visible})
  })
  showDrawer()
  await screen.findByRole('group', {name: 'Динамика товара за 14 дней'})

  // When
  fireEvent.click(screen.getByRole('tab', {name: 'История'}))
  fireEvent.click(screen.getByRole('button', {name: '7 дней'}))
  await screen.findByRole('group', {name: 'Динамика товара за 7 дней'})
  fireEvent.click(screen.getByText('Данные по дням'))

  // Then
  expect(screen.getAllByRole('rowheader').map(cell => cell.textContent)).toEqual(['2026-12-20'])
  fireEvent.click(screen.getByRole('tab', {name: 'Экономика'}))
  expect(screen.getByRole('group', {name: /Динамика товара/}).getAttribute('aria-label')).toBe('Динамика товара за 7 дней')
  expect(reads.filter(path => path.includes('/history?'))).toEqual([14, 7].map(days => 'GET /history?days=' + days + '&store=GOGOL&article=A-17'))
})

function LiveCalculator({detail = product}: {detail?: Detail}) {
  const [calculation, setCalculation] = useState<Calculation | null>(null)
  return <Calculator product={detail} calculation={calculation} setCalculation={setCalculation} onApplied={vi.fn()} />
}

function showDrawer(paused = false) {
  return render(<ProductDrawer product={{...product, stock_paused: paused}} period="period_days=7"
    userId={1} onClose={vi.fn()} openProduct={vi.fn()} />)
}

type Edit = {field: string; value: number | string | null}
type RequestBody = {values: Record<string, unknown>; edits: Edit[]}

function mockCalculation(
  respond: (action: string, body: RequestBody) => Promise<Response> | Response,
  read = (_url: URL) => Promise.resolve(Response.json({items: [], rows: []})),
) {
  const posts: {action: string; body: RequestBody; store: string | null; article: string | null}[] = []
  vi.stubGlobal('fetch', (input: string, options?: RequestInit) => {
    const url = new URL(requestPath(input), 'http://localhost')
    if (options?.method !== 'POST') return read(url)
    const action = url.pathname.split('/ozon')[1]
    const body = JSON.parse(String(options.body)) as RequestBody
    posts.push({action, body, store: url.searchParams.get('store'), article: url.searchParams.get('article')})
    return Promise.resolve(respond(action, body))
  })
  return posts
}

const tick = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms))
const field = (name: string | RegExp) => screen.getByRole<HTMLInputElement>('textbox', {name})
const savePrice = () => screen.getByRole<HTMLButtonElement>('button', {name: 'Сохранить цену'})
const profit = () => screen.getByText('Чистая прибыль на штуку', {exact: true}).parentElement?.textContent
const historyFixture = storageApi()

// allureid: ce2c74ce-b66d-45b0-8a80-152e49f7440f
test('логистика FBO повторяет чтение маршрутов и подставляет рассчитанный расход', async () => {
  // Given
  vi.useFakeTimers()
  const detail = {...product, logistics: {...product.logistics, snapshot: {
    ...product.logistics.snapshot, actual_per_unit: 64, inputs: {forward: 43, reverse: 12},
  }}} as Detail
  let tariffReads = 0
  const posts = mockCalculation((action, body) => {
    if (action === '/prices/calculate') return Response.json(body.values)
    if (action === '/logistics/calculate') return Response.json({total: 76, volume: {forward: 55, reverse: 21}})
    return Response.json({...body.values, logistics_amount: 76, result: {margin: 120}})
  }, async url => {
    if (!url.pathname.endsWith('/logistics/tariffs')) return Response.json({items: [], rows: []})
    return ++tariffReads === 1 ? Response.json({}, {status: 502})
      : Response.json({available: true, origins: ['Москва'], destinations: ['Казань']})
  })
  render(<LiveCalculator detail={detail} />)

  // When
  fireEvent.click(screen.getByRole('switch', {name: 'Подробный расчёт'}))
  await tick(0)
  expect(tariffReads).toBe(0)
  fireEvent.click(screen.getByRole('button', {name: 'Подробная логистика FBO'}))
  expect(screen.getByLabelText('Загружаем тарифы перевозки')).toBeTruthy()
  await tick(0)
  expect(screen.getByText('Логистика по начислениям · 64 ₽/шт.')).toBeTruthy()
  fireEvent.click(screen.getByLabelText('Подробности расчёта логистики'))
  fireEvent.click(screen.getByRole('button', {name: 'Повторить'}))
  await tick(0)
  for (const [label, value] of [['Откуда', 'Москва'], ['Куда', 'Казань'], ['Кластер возврата', 'Москва']]) {
    fireEvent.change(screen.getByRole('combobox', {name: label}), {target: {value}})
  }
  fireEvent.change(field('Объём, л'), {target: {value: '1,5'}})
  fireEvent.click(screen.getByRole('button', {name: 'Оценить логистику'}))
  await tick(0)

  // Then
  expect(tariffReads).toBe(2)
  expect(posts[0]).toMatchObject({action: '/logistics/calculate', body: {forward: 43, reverse: 12, volume: {
    volume_l: '1.5', origin: 'Москва', destination: 'Казань', return_cluster: 'Москва', seller_price: 900,
  }}})
  expect(screen.getByText(/Логистика по сценарию · 76 ₽\/шт.*Перевозка 55 ₽ · Возврат 21 ₽/)).toBeTruthy()
  await tick(450)
  expect(posts[2].body.edits).toEqual([{field: 'logistics_amount', value: '76'}])
  expect(field('Логистика').value).toBe('76')
})

// allureid: eaf1a3e9-b807-4d3c-be2f-5d1d235100ac
test('для новинки ручная логистика уточняет тарифную оценку, очистка восстанавливает её', async () => {
  // Given
  vi.useFakeTimers()
  const detail = {...product, new_product_costs: {storage: null, logistics: {volume_l: 2}}} as Detail
  const reads: string[] = []
  let firstEstimate!: () => void
  let requested = false
  const posts = mockCalculation((action, body) => {
    if (action === '/prices/calculate') return Response.json(body.values)
    const overrides = body.values.new_logistics_overrides as {forward?: string} | null
    const response = Response.json({...body.values, result: {margin: 120}, new_logistics_estimate: {
      inputs: {forward: overrides?.forward ?? 50}, total: overrides?.forward ? 82.50 : 70,
    }})
    if (requested) return response
    requested = true
    return new Promise(resolve => {firstEstimate = () => resolve(response)})
  }, async url => {
    reads.push(url.pathname)
    return Response.json({items: [], rows: []})
  })
  render(<LiveCalculator detail={detail} />)

  // When
  fireEvent.click(screen.getByRole('switch', {name: 'Подробный расчёт'}))
  fireEvent.click(screen.getByRole('button', {name: 'Подробная логистика FBO'}))
  await tick(0)
  expect(screen.getByLabelText('Рассчитываем логистику')).toBeTruthy()
  await act(async () => firstEstimate())

  // Then
  expect(screen.getByText('Тарифная оценка · Объём упаковки 2 л')).toBeTruthy()
  expect(field('Прямая логистика').value).toBe('50')
  expect(screen.getByText('Логистика по сценарию · 70 ₽/шт.')).toBeTruthy()
  fireEvent.change(field('Прямая логистика'), {target: {value: '62,50'}})
  fireEvent.click(screen.getByRole('button', {name: 'Оценить логистику'}))
  await tick(0)
  expect(posts[3].body.values.new_logistics_overrides).toEqual({forward: '62.50'})
  expect(screen.getByText('Логистика по сценарию · 82,5 ₽/шт.')).toBeTruthy()
  fireEvent.change(field('Прямая логистика'), {target: {value: ''}})
  fireEvent.click(screen.getByRole('button', {name: 'Оценить логистику'}))
  await tick(0)
  expect(posts[5].body.values.new_logistics_overrides).toEqual({})
  expect(field('Прямая логистика').value).toBe('50')
  expect(screen.getByText('Логистика по сценарию · 70 ₽/шт.')).toBeTruthy()
  expect(posts.map(post => post.action)).toEqual(Array(3).fill(['/prices/calculate', '/calculator/calculate']).flat())
  expect(reads.some(path => path.endsWith('/logistics/tariffs'))).toBe(false)
})

// allureid: 97717f55-2522-4a83-bd28-866cd92ba3f9
test('пересчёт без правок использует исходный сценарий и показывает новый итог', async () => {
  // Given
  const posts = mockCalculation((action, body) => action === '/prices/calculate' ? Response.json(body.values)
    : Response.json({...body.values, result: {margin: 132}}))
  const user = userEvent.setup()
  render(<LiveCalculator />)

  // When
  await user.click(screen.getByRole('button', {name: 'Пересчитать'}))

  // Then
  await screen.findByText(/132 ₽/)
  expect(posts).toMatchObject([
    {action: '/prices/calculate', store: 'GOGOL', article: 'A-17', body: {initialize: true, values: {base_price: 1000}, edits: []}},
    {action: '/calculator/calculate', store: 'GOGOL', article: 'A-17', body: {values: {purchase: 400, fulfillment: 35}, edits: []}},
  ])
})

// allureid: bc37a7d3-becf-477a-be4e-1256c2031560
test('неполный сценарий показывает прочерки и объясняет источники в справке', async () => {
  // Given
  vi.useFakeTimers()
  const detail = {...product, details: {...product.details, purchase_cost: null, source_row: 12, source_sheet_title: 'OZON тест'},
    storage: {snapshot: null}, price: {...product.price, black_price: {
      ...product.price.black_price, received_at: '2026-12-29T07:00:00Z', stale: true,
    }}} as Detail
  mockCalculation((action, body) => action === '/prices/calculate' ? Response.json(body.values) : Response.json({
    ...body.values, storage_amount: null, result: {margin: null, margin_percent: null, roi: null, missing: ['purchase']},
  }))
  render(<LiveCalculator detail={detail} />)

  // When
  fireEvent.click(screen.getByRole('switch', {name: 'Подробный расчёт'}))
  fireEvent.click(screen.getByRole('button', {name: 'Пересчитать'}))
  await tick(0)

  // Then
  expect(field('Закупка').value).toBe('')
  expect(field(/Хранение на штуку/).value).toBe('')
  expect(field('ФФ').value).toBe('35')
  expect(profit()).toContain('—')
  fireEvent.click(screen.getByRole('button', {name: 'Источники и формулы расчёта'}))
  const help = screen.getByRole('dialog', {name: 'Источники и формулы расчёта'})
  expect(help.textContent).toContain('OZON тест · строка 12')
  expect(help.textContent).toMatch(/Цена с СПП · 810 ₽.*10:00 МСК · данные устарели/)
  expect(help.textContent).toMatch(/Хранение · Нет снимка/)
  expect(help.textContent).toContain('Не хватает данных для расчёта — Закупка')
})

// allureid: 50f08a46-b1eb-495a-a495-9f964c99b4e6
test('ошибка тарифов допускает отдельный повтор и возвращает подпись категории', async () => {
  // Given
  vi.useFakeTimers()
  const reads: string[] = []
  mockCalculation(() => Response.json({}), async url => {
    const action = url.pathname.split('/ozon')[1]
    reads.push(action)
    if (action === '/category') return Response.json({tariff_id: 'T1'})
    if (action !== '/tariffs') return Response.json({rows: []})
    return reads.filter(read => read === '/tariffs').length === 1 ? Response.json({}, {status: 502})
      : Response.json({items: [{id: 'T1', group: 'Дом', category: 'Кухня', type_name: 'Посуда'}]})
  })
  render(<LiveCalculator />)

  // When
  fireEvent.click(screen.getByRole('switch', {name: 'Подробный расчёт'}))
  await tick(0)
  expect(screen.queryByRole('combobox', {name: 'Категория Ozon'})).toBeNull()
  fireEvent.click(screen.getByRole('button', {name: 'Источники и формулы расчёта'}))
  expect(screen.getByRole('alert').textContent).toContain('Не удалось выполнить запрос')
  fireEvent.click(screen.getByRole('button', {name: 'Повторить'}))
  await tick(0)
  fireEvent.click(screen.getByRole('button', {name: 'Закрыть справку'}))

  // Then
  expect(reads).toEqual(['/reports/target-price', '/category', '/tariffs', '/tariffs'])
  expect(screen.getByRole<HTMLOptionElement>('option', {name: 'Дом · Кухня · Посуда'}).selected).toBe(true)
})

// allureid: df419ac4-fb50-49c9-bb05-48748d925d09
test('адресный повтор чтения цели позволяет подставить её в цену с Кошельком', async () => {
  // Given
  vi.useFakeTimers()
  const reads: string[] = []
  const posts = mockCalculation((action, body) => action === '/prices/calculate'
    ? Response.json({...body.values, green_price: 760}) : Response.json({result: {margin: 130}}), async url => {
    reads.push(url.search)
    if (reads.length === 1) return Response.json({}, {status: 502})
    return Response.json({rows: [
      {article: 'A-17', store_slug: 'OTHER', target_price: 999},
      {article: 'A-17', store_slug: 'GOGOL', target_price: 760},
    ]})
  })
  render(<LiveCalculator />)
  await tick(0)
  const target = () => screen.queryByRole('button', {name: /Подставить целевую цену/})
  expect(target()).toBeNull()

  // When
  fireEvent.click(screen.getByRole('button', {name: 'Источники и формулы расчёта'}))
  fireEvent.click(screen.getByRole('button', {name: 'Повторить'}))
  await tick(0)
  fireEvent.click(screen.getByRole('button', {name: 'Закрыть справку'}))
  expect(target()?.textContent).toBe('760 ₽')
  fireEvent.click(target()!)

  // Then
  expect(reads).toEqual(['?store=GOGOL&article=A-17', '?store=GOGOL&article=A-17'])
  expect(field(/Цена с Кошельком/).value).toBe('760')
  await tick(450)
  expect(posts[0].body.edits).toEqual([{field: 'green_price', value: '760'}])
  expect(posts.map(post => post.action)).toEqual(['/prices/calculate', '/calculator/calculate'])
  expect(profit()).toContain('130 ₽')
})

// allureid: 40331e4b-31c5-451f-8291-ed7a8343f9a9
test('сценарий рекламы разделяет CPC и CPO и показывает покрытие закрытой недели', async () => {
  // Given
  vi.useFakeTimers()
  const detail = {...product, calculator: {
    ...product.calculator!, orders_count: 25, turnover: 7500, click_spend: 240, order_spend: 120,
    clicks: {drr: 4}, orders: {drr: 2}, click_per_unit: 12, order_per_unit: 6, advertising_week: {
      period: {start: '2026-12-22', end: '2026-12-28'},
      missing_dates: ['2026-12-24'], partial_dates: ['2026-12-27'],
    },
  }} as Detail
  const posts = mockCalculation((action, body) => action === '/prices/calculate' ? Response.json(body.values)
    : Response.json({...body.values, ...Object.fromEntries(body.edits.map(edit => [edit.field, edit.value])), result: {margin: 120}}))
  render(<LiveCalculator detail={detail} />)

  // When
  fireEvent.click(screen.getByRole('switch', {name: 'Подробный расчёт'}))
  await tick(0)

  // Then
  expect(field(/Заказы без ранних отмен/).value).toBe('25')
  expect(field(/ТО без ранних отмен/).value).toBe('7500')
  for (const [name, values] of [['Расходы за клики', ['4', '12', '240']], ['Расходы за заказы', ['2', '6', '120']]] as const) {
    const group = within(screen.getByRole('group', {name}))
    expect(['ДРР', 'На штуку', 'Всего'].map(label => field(name + ' · ' + label).value)).toEqual(values)
    fireEvent.click(group.getByRole('button', {name: 'Пояснение: ' + name}))
    const help = screen.getByRole('dialog', {name})
    expect(help.textContent).toContain('22.12.2026 — 28.12.2026')
    expect(help.textContent).toContain('Нет полных данных за 24.12.2026')
    expect(help.textContent).toContain('Неполные или устаревшие данные за 27.12.2026')
    fireEvent.click(screen.getByRole('button', {name: 'Закрыть справку'}))
  }
  fireEvent.change(field('Расходы за клики · ДРР'), {target: {value: '5,5'}})
  await tick(450)
  fireEvent.change(field('Расходы за заказы · Всего'), {target: {value: '150'}})
  await tick(450)
  expect(posts[1].body.edits).toEqual([{field: 'click_drr', value: '5.5'}])
  expect(posts[3].body.edits).toContainEqual({field: 'order_spend', value: '150'})
  expect(field('Расходы за клики · ДРР').value).toBe('5.5')
  expect(field('Расходы за заказы · Всего').value).toBe('150')
  expect(posts.every(post => post.action.endsWith('/calculate'))).toBe(true)
})

test.each([
  // allureid: 9cec6c26-9840-4a61-a064-ff523fd2111c
  {pausedInCatalog: true},
  // allureid: abe5893c-2484-486f-bcb6-328577150f60
  {pausedInCatalog: false},
])('приостановка сохраняет историю, каталог сообщил о паузе: $pausedInCatalog', async ({pausedInCatalog}) => {
  // Given
  const reads: string[] = []
  vi.stubGlobal('fetch', (input: string) => {
    const path = requestPath(input)
    reads.push(path)
    return path.includes('/ozon?') ? Promise.resolve(Response.json({product: {...product, stock_paused: true}}))
      : historyFixture.fetch(path)
  })

  // When
  showDrawer(pausedInCatalog)
  await screen.findByText(/Расчёты возобновятся при поступлении товара/)
  fireEvent.click(screen.getByRole('tab', {name: 'История'}))

  // Then
  expect(screen.getAllByRole('tab').map(tab => tab.textContent)).toEqual(['Экономика', 'История'])
  expect(screen.queryByRole('switch', {name: 'Подробный расчёт'})).toBeNull()
  expect(screen.queryByRole('button', {name: 'Сохранить цену'})).toBeNull()
  await screen.findByRole('group', {name: 'Динамика товара за 14 дней'})
  expect(reads.map(path => path.split('/ozon')[1])).toEqual([
    ...pausedInCatalog ? [] : ['?period_days=7&stock=all&store=GOGOL&article=A-17'],
    '/history?days=14&store=GOGOL&article=A-17',
  ])
})

// allureid: aaed8f19-464f-4c31-8713-0399d6f2fe88
test('карточка после 502 повторяет только адресное чтение и открывает расчёт', async () => {
  // Given
  const reads: string[] = []
  let fail!: (response: Response) => void
  vi.stubGlobal('fetch', (input: string) => {
    const path = requestPath(input)
    reads.push(path.split('/ozon')[1])
    if (reads.length === 1) return new Promise<Response>(resolve => {fail = resolve})
    return path.includes('/ozon?') ? Promise.resolve(Response.json({product})) : historyFixture.fetch(path)
  })
  showDrawer()
  expect(screen.getByLabelText('Загружаем карточку товара')).toBeTruthy()
  expect(screen.queryByRole('switch', {name: 'Подробный расчёт'})).toBeNull()

  // When
  await act(async () => fail(Response.json({}, {status: 502})))
  fireEvent.click(screen.getByRole('button', {name: 'Повторить'}))

  // Then
  await screen.findByRole('heading', {name: 'Расчёт чистой прибыли'})
  expect(screen.getByRole('tab', {name: 'Акции'})).toBeTruthy()
  fireEvent.click(screen.getByRole('tab', {name: 'История'}))
  await screen.findByRole('group', {name: 'Динамика товара за 14 дней'})
  expect(reads.slice(0, 2)).toEqual(Array(2).fill('?period_days=7&stock=all&store=GOGOL&article=A-17'))
  expect(reads.slice(2).sort()).toEqual(['/history?days=14&store=GOGOL&article=A-17', '/reports/target-price?store=GOGOL&article=A-17'])
})

// allureid: a13933b8-d975-413d-88e7-e1b7b9a1e31f
test('черновик и раскрытые подробности переживают переход на вкладку истории', async () => {
  // Given
  vi.useFakeTimers()
  let finish!: () => void
  const reads: string[] = []
  const posts = mockCalculation((action, body) => action === '/prices/calculate' ? Response.json(body.values)
    : new Promise(resolve => {finish = () => resolve(Response.json({...body.values, purchase: 410, result: {margin: 110}}))}),
  async url => {
    const path = url.pathname + url.search
    reads.push(path)
    return path.includes('/ozon?') ? Response.json({product}) : historyFixture.fetch(path)
  })
  showDrawer()
  await tick(0)
  const mode = screen.getByRole<HTMLInputElement>('switch', {name: 'Подробный расчёт'})
  fireEvent.click(mode)
  await tick(0)
  fireEvent.change(field('Закупка'), {target: {value: '410'}})
  await tick(450)
  const initialReads = [...reads]

  // When
  const economics = screen.getByRole('tab', {name: 'Экономика'})
  fireEvent.keyDown(economics, {key: 'End'})
  const related = screen.getByRole('tab', {name: 'Связанные товары'})
  expect(document.activeElement).toBe(related)
  fireEvent.keyDown(related, {key: 'ArrowLeft'})
  fireEvent.keyDown(screen.getByRole('tab', {name: 'История'}), {key: 'ArrowLeft'})
  const parameters = screen.getByRole('tab', {name: 'Параметры'})
  expect(parameters.getAttribute('aria-selected')).toBe('true')
  expect(document.activeElement).toBe(parameters)
  fireEvent.keyDown(parameters, {key: 'ArrowRight'})
  const history = screen.getByRole('tab', {name: 'История'})
  expect(history.getAttribute('aria-selected')).toBe('true')
  expect(document.activeElement).toBe(history)
  expect(screen.getByRole('group', {name: 'Динамика товара за 14 дней'})).toBeTruthy()
  fireEvent.keyDown(history, {key: 'Home'})

  // Then
  expect(document.activeElement).toBe(economics)
  expect(mode.checked).toBe(true)
  expect(field('Закупка').value).toBe('410')
  expect(savePrice().disabled).toBe(true)
  await act(async () => finish())
  expect(profit()).toContain('110 ₽')
  fireEvent.click(mode)
  fireEvent.click(mode)
  await tick(450)
  expect(field('Закупка').value).toBe('410')
  expect(posts.map(post => post.action)).toEqual(['/prices/calculate', '/calculator/calculate'])
  expect(reads.filter(path => !path.includes('/related?'))).toEqual(initialReads)
})

// allureid: b9d71edb-e1fb-4c99-8380-9b6f108be6c4
test('очистка ФФ и ручной ноль сохраняют разный смысл в запросе и сводке', async () => {
  // Given
  vi.useFakeTimers()
  const posts = mockCalculation((action, body) => {
    if (action === '/prices/calculate') return Response.json(body.values)
    const fulfillment = body.edits[0].value
    const value = fulfillment === null ? null : Number(fulfillment)
    return Response.json({...body.values, fulfillment, result: {margin: value, margin_percent: value, roi: value}})
  })
  render(<LiveCalculator />)
  expect(field('ФФ').value).toBe('35')

  // When
  fireEvent.change(field('ФФ'), {target: {value: ''}})
  await tick(450)

  // Then
  expect(posts[1].body.edits).toEqual([{field: 'fulfillment', value: null}])
  expect(field('ФФ').value).toBe('')
  expect(field('ФФ').placeholder).toBe('—')
  expect(profit()).toContain('—')
  fireEvent.change(field('ФФ'), {target: {value: '0'}})
  await tick(450)
  expect(posts[3].body.edits).toEqual([{field: 'fulfillment', value: '0'}])
  expect(field('ФФ').value).toBe('0')
  expect(profit()).toContain('0 ₽')
  expect(screen.getByText('ROI').parentElement?.textContent).toContain('0%')
})

// allureid: fd46f8da-17ee-44d4-86a0-cbc6727afaf0
test('связанная комиссия и поправка сценария редактируются независимо', async () => {
  // Given
  vi.useFakeTimers()
  const rates = {vat_percent: 5, vat_amount: 45, usn_percent: 6, usn_amount: 54, acquiring_amount: 13.5}
  const posts = mockCalculation((action, body) => {
    const edits = Object.fromEntries(body.edits.map(edit => [edit.field, edit.value]))
    if (action === '/prices/calculate') return Response.json({...body.values, spp_percent: 10, wallet_percent: 10, ...edits})
    return Response.json({...body.values, ...rates, ...edits, result: {margin: 110}})
  })
  render(<LiveCalculator />)
  fireEvent.click(screen.getByRole('switch', {name: 'Подробный расчёт'}))
  fireEvent.click(screen.getByRole('button', {name: 'Пересчитать'}))
  await tick(0)
  const taxes = within(screen.getByRole('group', {name: 'Подробные расходы'}))
  expect(taxes.getByRole<HTMLInputElement>('textbox', {name: 'НДС, %'}).value).toBe('5')
  expect(taxes.getByRole<HTMLInputElement>('textbox', {name: 'НДС'}).value).toBe('45')
  expect(field('СПП, %').value).toBe('10')
  expect(field('Кошелёк, %').value).toBe('10')

  // When
  fireEvent.change(field('Комиссия Ozon, ₽'), {target: {value: '118'}})
  await tick(450)
  fireEvent.change(field('Комиссия Ozon FBO'), {target: {value: '123'}})
  await tick(450)

  // Then
  expect(posts[2].body.edits).toEqual([{field: 'commission_amount', value: '118'}])
  expect(posts[4].body.edits).toEqual([{field: 'commission_amount', value: '118'}])
  expect(posts[5].body.edits.at(-1)).toEqual({field: 'commission_amount', value: '123'})
  expect(field('Комиссия Ozon, ₽').value).toBe('118')
  expect(field('Комиссия Ozon FBO').value).toBe('123')
  expect(taxes.getByRole<HTMLInputElement>('textbox', {name: 'УСН'}).value).toBe('54')
})

// allureid: 55126aaf-c202-4df5-a2f8-f6ec6f7a0623
test('категория загружается по запросу, повтор адресный, сворачивание не отправляет запись', async () => {
  // Given
  vi.useFakeTimers()
  const reads: string[] = []
  let first = true
  let release!: () => void
  const ready = new Promise<void>(resolve => {release = resolve})
  const posts = mockCalculation((action, body) => action === '/prices/calculate' ? Response.json({...body.values, seller_price: 920})
    : Response.json({...body.values, result: {margin: 137}}), async url => {
    const path = url.pathname.split('/ozon')[1]
    reads.push(path + url.search)
    if (path === '/category' || path === '/tariffs') await ready
    if (path === '/category') {
      if (first) {
        first = false
        return Response.json({detail: 'Ошибка категории'}, {status: 502})
      }
      return Response.json({tariff_id: 'T1'})
    }
    return Response.json({rows: [], items: [
      {id: 'T1', group: 'Дом', category: 'Хранение', type_name: 'Контейнер'},
      {id: 'T2', group: 'Дом', category: 'Кухня', type_name: 'Посуда'},
    ]})
  })
  render(<LiveCalculator />)
  const mode = screen.getByRole('switch', {name: 'Подробный расчёт'})
  await tick(0)
  expect(reads).toEqual(['/reports/target-price?store=GOGOL&article=A-17'])

  // When
  fireEvent.click(mode)
  expect(screen.getByLabelText('Загружаем категории Ozon')).toBeTruthy()
  release()
  await tick(0)
  fireEvent.click(screen.getByRole('button', {name: 'Источники и формулы расчёта'}))
  expect(screen.getByRole('alert').textContent).toContain('Не удалось выполнить запрос')
  fireEvent.click(screen.getByRole('button', {name: 'Повторить'}))
  await tick(0)
  fireEvent.click(screen.getByRole('button', {name: 'Закрыть справку'}))

  // Then
  expect(reads).toEqual(['/reports/target-price?store=GOGOL&article=A-17',
    '/category?store=GOGOL&article=A-17', '/tariffs', '/category?store=GOGOL&article=A-17'])
  expect(screen.getByRole<HTMLSelectElement>('combobox', {name: 'Категория Ozon'}).value).toBe('T1')
  fireEvent.change(screen.getByRole('searchbox', {name: 'Поиск категории'}), {target: {value: 'Посуда'}})
  expect(screen.getAllByRole('option').some(option => option.textContent?.includes('Контейнер'))).toBe(true)
  fireEvent.change(screen.getByRole('combobox', {name: 'Категория Ozon'}), {target: {value: 'T2'}})
  await tick(450)
  expect(posts[0].body).toMatchObject({tariff_id: 'T2', product_tariff_id: 'T1'})
  expect(field(/Цена с учётом акции/).value).toBe('920')
  expect(profit()).toContain('137 ₽')
  fireEvent.click(mode)
  await tick(450)
  expect(posts.map(post => post.action)).toEqual(['/prices/calculate', '/calculator/calculate'])
  expect(screen.queryByRole('combobox', {name: 'Категория Ozon'})).toBeNull()
})

// allureid: 36dca8bd-96be-44a5-817f-861032f9791b
test('ручной повтор после 422 отменяет отложенный пересчёт и принимает исправление', async () => {
  // Given
  vi.useFakeTimers()
  let accept!: (response: Response) => void
  const posts = mockCalculation((action, body) => {
    if (action === '/prices/calculate') return Response.json(body.values)
    if (body.edits[0].value === '-1') return Response.json({detail: 'ФФ: сумма меньше 0'}, {status: 422})
    return new Promise(resolve => {accept = resolve})
  })
  render(<LiveCalculator />)
  fireEvent.change(field('ФФ'), {target: {value: '-1'}})
  await tick(450)
  expect(screen.getByRole('alert').textContent).toContain('Проверьте введённые данные')
  expect(field('ФФ').value).toBe('-1')
  expect(savePrice().disabled).toBe(true)

  // When
  fireEvent.change(field('ФФ'), {target: {value: '15,50'}})
  fireEvent.click(screen.getByRole('button', {name: 'Пересчитать'}))
  await tick(100)
  expect(screen.getByLabelText('Пересчитываем маржу')).toBeTruthy()

  // Then
  expect(posts.map(post => post.action)).toEqual([
    '/prices/calculate', '/calculator/calculate', '/prices/calculate', '/calculator/calculate',
  ])
  expect(posts[3].body.edits).toEqual([{field: 'fulfillment', value: '15.50'}])
  expect(savePrice().disabled).toBe(true)
  await act(async () => accept(Response.json({fulfillment: '15.50', result: {margin: 145}})))
  await tick(450)
  expect(posts).toHaveLength(4)
  expect(field('ФФ').value).toBe('15.50')
  expect(profit()).toContain('145 ₽')
  expect(screen.queryByRole('alert')).toBeNull()
  expect(savePrice().disabled).toBe(false)
})

test.each([
  // allureid: 890db4e0-99a9-4809-aa7a-b3eaa02cc623
  {delayed: '/calculator/calculate', count: 4},
  // allureid: 1ab009af-1572-4385-9648-22c1eb1d477e
  {delayed: '/prices/calculate', count: 3},
])('запоздалый $delayed не заменяет свежие цены и итоги', async ({delayed, count}) => {
  // Given
  vi.useFakeTimers()
  const prices = (value: string) => ({base_price: value, seller_price: 1100, black_price: 950, green_price: value === '1200' ? 875 : 820})
  let release!: () => void
  const posts = mockCalculation((action, body) => {
    const isPrices = action === '/prices/calculate'
    const edit = body.edits[0]
    const first = isPrices ? edit.value === '1100' : body.edits.some(edit => edit.field === 'wallet_price' && edit.value === 820)
    const response = isPrices ? prices(String(edit.value)) : {result: {margin: first ? 111 : 222}}
    if (first && delayed === action) return new Promise(resolve => {release = () => resolve(Response.json(response))})
    return Response.json(response)
  })
  render(<LiveCalculator />)

  // When
  fireEvent.change(field(/Цена поставщика/), {target: {value: '1100'}})
  await tick(450)
  fireEvent.change(field(/Цена поставщика/), {target: {value: '1200'}})
  await tick(450)
  await act(async () => release())
  await tick(450)

  // Then
  expect(field(/Цена поставщика/).value).toBe('1200')
  expect(field(/Цена с Кошельком/).value).toBe('875')
  expect(profit()).toContain('222 ₽')
  expect(savePrice().disabled).toBe(false)
  expect(posts).toHaveLength(count)
})

test.each([
  // allureid: dcd67147-9490-4af8-9e37-ff0f0645057c
  {target: 'margin', value: 0, input: '', seller: 1150, label: 'Чистая прибыль на штуку', result: {margin: 0}, display: '0 ₽'},
  // allureid: 9e491765-617b-4a01-9dd2-101f0f6071e4
  {target: 'roi', value: '25.5', input: '25,5', seller: 1250, label: 'ROI', result: {roi: 25.5}, display: '25,5%'},
  // allureid: e09536a2-247a-4eab-8890-6553e7183b23
  {target: 'margin', value: '90.50', input: '90,50', seller: 1240, label: 'Чистая прибыль на штуку', result: {margin: 90.5}, display: '90,5 ₽'},
  // allureid: ed77b388-5340-417c-8ca1-892c85f18e01
  {target: 'margin_percent', value: '12.5', input: '12,5', seller: 1320, label: 'Чистая прибыль на штуку', result: {margin_percent: 12.5}, display: '12,5%'},
])('подбор $target=$value принимает цену и сводку из ответа', async ({target, value, input, seller, label, result, display}) => {
  // Given
  vi.useFakeTimers()
  let finish!: () => void
  const posts = mockCalculation((action, body) => {
    const prices = {base_price: 1500, seller_price: seller, black_price: 1000, green_price: 950}
    if (action === '/prices/calculate') return Response.json(body.edits.length ? prices : body.values)
    if (action === '/calculator/calculate') return Response.json({...body.values, result})
    return new Promise(resolve => {finish = () => resolve(Response.json({values: {...body.values, result}, prices}))})
  })
  render(<LiveCalculator />)

  // When
  if (input) {
    fireEvent.change(screen.getByRole('combobox', {name: 'Подбор цены'}), {target: {value: target}})
    fireEvent.change(field('Целевое значение'), {target: {value: input}})
    fireEvent.click(screen.getByRole('button', {name: 'Подобрать'}))
  } else fireEvent.click(screen.getByRole('button', {name: 'Цена без убытка'}))
  await tick(0)

  // Then
  expect(posts.map(post => [post.action, post.store, post.article])).toEqual([
    ['/prices/calculate', 'GOGOL', 'A-17'], ['/calculator/target', 'GOGOL', 'A-17'],
  ])
  expect(posts[1].body).toMatchObject({target, value, values: {purchase: 400}, edits: [], prices: {values: {seller_price: 900}}})
  expect(savePrice().disabled).toBe(true)
  await act(async () => finish())
  await tick(450)
  expect(field(/Цена с учётом акции/).value).toBe(String(seller))
  expect(screen.getByText(label, {exact: true}).parentElement?.textContent).toContain(display)
  expect(savePrice().disabled).toBe(false)
  expect(posts.map(post => post.action)).toEqual([
    '/prices/calculate', '/calculator/target', '/prices/calculate', '/calculator/calculate',
  ])
})

// allureid: eb02bb15-852d-45a9-ace2-eb1c8c5ac3fc
test('последняя цена уходит через 450 мс, итоги берутся из двух ответов', async () => {
  // Given
  vi.useFakeTimers()
  const posts: {path: string; body: unknown}[] = []
  const linked = {base_price: '1100.50', seller_price: 990, black_price: 891, green_price: 801.9, commission_amount: '119.40'}
  let sendPrices!: (response: Response) => void
  let sendResult!: (response: Response) => void
  vi.stubGlobal('fetch', (input: string, options?: RequestInit) => {
    const path = requestPath(input)
    if (options?.method !== 'POST') return Promise.resolve(Response.json({rows: []}))
    posts.push({path, body: JSON.parse(String(options.body))})
    return new Promise<Response>(resolve => {
      if (path.includes('/prices/calculate?')) sendPrices = resolve
      else sendResult = resolve
    })
  })
  try {
    render(<LiveCalculator />)
    const price = screen.getByRole<HTMLInputElement>('textbox', {name: /Цена поставщика/})
    const save = screen.getByRole<HTMLButtonElement>('button', {name: 'Сохранить цену'})

    // When
    fireEvent.change(price, {target: {value: '1 100'}})
    await act(() => vi.advanceTimersByTimeAsync(300))
    fireEvent.change(price, {target: {value: '1100,50'}})
    await act(() => vi.advanceTimersByTimeAsync(449))

    // Then
    expect(price.value).toBe('1100.50')
    expect(posts).toHaveLength(0)
    expect(save.disabled).toBe(true)
    expect(screen.getByLabelText('Пересчитываем маржу')).toBeTruthy()
    await act(() => vi.advanceTimersByTimeAsync(1))
    expect(posts).toEqual([{path: expect.stringContaining('/prices/calculate?store=GOGOL&article=A-17'),
      body: expect.objectContaining({initialize: true, edits: [{field: 'base_price', value: '1100.50'}]})}])
    await act(async () => sendPrices(Response.json(linked)))
    expect(posts[1]).toEqual({path: expect.stringContaining('/calculator/calculate?store=GOGOL&article=A-17'),
      body: expect.objectContaining({edits: [
        {field: 'seller_price', value: 990}, {field: 'buyer_price', value: 891}, {field: 'wallet_price', value: 801.9},
        {field: 'commission_amount', value: '119.40'},
      ]})})
    expect(save.disabled).toBe(true)
    await act(async () => sendResult(Response.json({result: {margin: -20, margin_percent: -2.02, roi: -5}})))
    expect([/Цена поставщика/, /Цена с учётом акции/, /Цена с СПП/, /Цена с Кошельком/].map(name => field(name).value))
      .toEqual(['1100.50', '990', '891', '801.9'])
    expect(screen.getByText('Чистая прибыль на штуку').parentElement?.textContent).toMatch(/[−-]20 ₽/)
    expect(screen.getByText('Чистая прибыль на штуку').parentElement?.textContent).toMatch(/[−-]2,02%/)
    expect(screen.getByText('ROI').parentElement?.textContent).toMatch(/[−-]5%/)
    expect(save.disabled).toBe(false)
    expect(posts).toHaveLength(2)
  } finally {
    vi.useRealTimers()
  }
})
