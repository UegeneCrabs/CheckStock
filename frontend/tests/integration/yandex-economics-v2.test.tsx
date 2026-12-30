import { checkRange, choosePeriod } from '../fixtures/period'
import { cleanup, fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, it, vi } from 'vitest'
import { a, aName, b, bName, base, calculated, calculations, calculationPath, catalogPath, cell, commentsPath, contextPath, detail,
  inboundName, network, open, openCard, page, pending, products, stock, stores, turnoverPath, turnovers } from '../fixtures/yandex-economics'
import { useSession } from '../../src/auth/session'
import { readFileSync } from 'node:fs'
import { runInNewContext } from 'node:vm'
import type { Calculation } from '../../src/yandex-economics/api'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  useSession.getState().cancelCheck()
  useSession.setState({ session: { status: 'checking' } })
})

const address = () => screen.getByLabelText('Текущий адрес').textContent
const card = () => within(screen.getByRole('complementary', { name: /Маяк|Фонарь/ }))
const addressed = (url: URL) => url.pathname === calculationPath && url.searchParams.has('article')
const apiFailure = (status: number) => Response.json({ ok: false, error: 'Ошибка расчёта' }, { status })

const customPage = page + '?date_from=2026-10-01&date_to=2026-10-03'
const fullCoverage = { complete: true, days: 7, expected_days: 7, missing_parameters: {}, unavailable_dates: [] }
const table = () => within(screen.getByRole('table', { name: 'Товары Яндекс Маркета' }))
const yandexTable = () => document.querySelector<HTMLTableElement>('table[aria-label="Товары Яндекс Маркета"]')!
const turnoverValues = () => [...yandexTable().querySelectorAll('tbody [data-value-column="actual:0"]')]
  .map(cell => cell.textContent)
const withTurnover = (item: typeof a, turnover: number | null): Calculation => ({ ...item,
  economics_7d: { turnover, turnover_coverage: { complete: turnover !== null } } })

// allureid: 7c02b42a-cfba-4a4e-887d-5e24c04ca358
it('показывает отсортированные строки и итог сразу после ТО', async () => {
  // Given
  const amounts = pending(), catalog = pending(), quantities = pending(), metrics = pending(), context = pending()
  const responses = new Map([[turnoverPath, amounts], [catalogPath, catalog], [base + '/stock', quantities],
    [calculationPath, metrics], [contextPath, context]])
  const requests = network(url => responses.get(url.pathname)?.response)

  // When
  open()

  // Then
  expect(yandexTable().querySelector('tbody td .economics-skeleton')).toBeTruthy()
  expect(yandexTable().querySelector('tbody button')).toBeNull()
  await amounts.finish(turnovers([withTurnover(b, 80), withTurnover(a, 400)]))
  expect(turnoverValues()).toEqual(['400,00 ₽', '80,00 ₽'])
  expect(cell('Итого · 2', 'ТО, ₽')).toBe('480,00 ₽')
  expect(yandexTable().querySelector('tbody [data-value-column="actual:1"] .economics-skeleton')).toBeTruthy()
  expect(requests.mock.calls.map(([path]) => new URL(path, 'https://ui.test').pathname).sort())
    .toEqual([...responses.keys(), commentsPath].sort())

  // When
  await catalog.finish(Response.json({ products }))
  await quantities.finish(Response.json({ stock }))
  await metrics.finish(calculated(calculations))
  await context.finish(Response.json({ stores }))

  // Then
  expect(table().getByRole('button', { name: aName })).toBeTruthy()
  expect(turnoverValues()).toEqual(['400,00 ₽', '80,00 ₽'])
})

// allureid: a8348370-2d55-45e2-8412-728c496a46bb
it('дожидается ТО и сохраняет его вместо значений из расчёта', async () => {
  // Given
  const amounts = pending()
  const requests = network(url => url.pathname === turnoverPath ? amounts.response : url.pathname === calculationPath
    ? calculated([{ ...withTurnover(a, 300), economics_7d: { turnover: 300, margin: 25 } }, withTurnover(b, 12)])
    : undefined)

  // When
  open()
  await waitFor(() => expect(requests).toHaveBeenCalledTimes(6))

  // Then
  expect(table().queryByRole('button', { name: aName })).toBeNull()
  expect(yandexTable().querySelector('tbody td .economics-skeleton')).toBeTruthy()

  // When
  await amounts.finish(turnovers([withTurnover(a, 50), withTurnover(b, 190)]))

  // Then
  expect(turnoverValues()).toEqual(['190,00 ₽', '50,00 ₽'])
  expect(cell('Итого · 2', 'ТО, ₽')).toBe('240,00 ₽')
  expect(cell(aName, 'Маржа, ₽')).toBe('25,00 ₽')
  expect(cell(bName, 'Доступно к продаже')).toBe('0')
  expect(requests.mock.calls.some(([path]) => addressed(new URL(path, 'https://ui.test')))).toBe(false)
})

// allureid: 91e09fd5-3f1a-4fdd-a03d-204d6a492a75
it('заполняет данные кабинетов по мере получения независимых ответов', async () => {
  // Given
  const catalog = pending(), quantities = pending(), metrics = pending(), context = pending()
  network(url => {
    if (url.pathname === turnoverPath) return turnovers([
      withTurnover(b, 20), { ...a, economics_7d: { turnover: 500, turnover_coverage: { complete: false } } },
    ])
    return new Map([[catalogPath, catalog], [base + '/stock', quantities], [calculationPath, metrics],
      [contextPath, context]]).get(url.pathname)?.response
  })

  // When
  open()
  await waitFor(() => expect(turnoverValues()).toEqual(['500,00 ₽', '20,00 ₽']))
  await catalog.finish(Response.json({ products: products.map(item => item.name === aName
    ? { ...item, rating: 4.8, image_url: '/static/a.png', tag_data: { status: 'Мало' } } : item) }))

  // Then
  const first = yandexTable().tBodies[0].rows[0]
  expect(within(first).getByRole('button', { name: aName })).toBeTruthy()
  expect(within(first).getByText('Мало')).toBeTruthy()
  expect(within(first).getByText('4,8')).toBeTruthy()
  expect(first.querySelector('img')?.getAttribute('src')).toBe('/static/a.png')
  expect(first.querySelector('[data-value-column="actual:0"]')?.getAttribute('title')).toBe('Неполные данные.')
  expect(first.querySelector('[data-value-column="stock:0"] .economics-skeleton')).toBeTruthy()

  // When
  await metrics.finish(calculated(calculations))

  // Then
  expect(within(first).getByTitle('Цена покупателя').textContent).toBe('870,00 ₽')
  expect(cell(aName, 'Маржа, ₽')).toBe('-30,00 ₽')
  expect(cell(bName, 'Затраты, ₽')).toBe('—')

  // When
  await quantities.finish(Response.json({ stock }))
  await context.finish(Response.json({ stores }))

  // Then
  expect(cell(aName, 'Доступно к продаже')).toBe('9')
  expect(within(first).getByText('Кабинет S')).toBeTruthy()
  expect(cell('Итого · 2', 'ТО, ₽')).toBe('520,00 ₽')
  expect(turnoverValues()).toEqual(['500,00 ₽', '20,00 ₽'])
})

// allureid: 399211ea-fb40-4bd9-901e-bdcc0e4f564e
it('при сбое первого ТО показывает баннер и повторяет только ТО', async () => {
  // Given
  const first = pending(), second = pending()
  let attempts = 0
  const requests = network(url => url.pathname === turnoverPath ? (++attempts === 1 ? first.response : second.response) : undefined)

  // When
  open(page + '?period_days=14')
  await waitFor(() => expect(requests).toHaveBeenCalledTimes(6))
  await first.finish(apiFailure(500))

  // Then
  expect(screen.queryByRole('table')).toBeNull()
  const retry = within(screen.getByRole('alert')).getByRole('button', { name: 'Повторить' })

  // When
  fireEvent.click(retry)
  await waitFor(() => expect(requests).toHaveBeenCalledTimes(6))

  // Then
  expect(screen.queryByRole('table')).toBeNull()
  expect(screen.getByRole('button', { name: 'Повторить' }).hasAttribute('disabled')).toBe(true)
  const url = new URL(requests.mock.calls.at(-1)![0], 'https://ui.test')
  expect(url.pathname).toBe(turnoverPath)
  expect(Object.fromEntries(url.searchParams)).toEqual({ scope: 'unit_economics', period_days: '14' })
  await second.finish(turnovers([withTurnover(a, 200)], url.searchParams))
  expect(cell('Итого · 1', 'ТО, ₽')).toBe('200,00 ₽')
})

function metric(group: string, index: number, rowName = /Маяк/) {
  const row = screen.getByRole('row', { name: rowName })
  return row.querySelectorAll(`[data-column-group="${group}"]`)[index]
}

const productTitles = () => [...yandexTable().querySelectorAll('tbody .ue1c-product-name')].map(button => button.textContent)
const productKeys = () => [...yandexTable().querySelectorAll<HTMLButtonElement>('tbody .ue1c-product-name')]
  .map(button => JSON.parse(button.dataset.productKey!) as [string, string])

// allureid: 066bd99a-55f8-4473-b0a9-7c1d836a30e8
it('порядок ТО стабилен для равных значений и итог охватывает все страницы', async () => {
  // Given
  const items = [withTurnover({store_slug:'a',article:'HIGH'},200),
    withTurnover({store_slug:'b',article:'A-TIE'},90), withTurnover({store_slug:'a',article:'B-TIE'},90),
    withTurnover({store_slug:'a',article:'A-TIE'},90), ...Array.from({length:15}, (_,i) =>
      withTurnover({store_slug:'a',article:'MID-' + String(i + 1).padStart(2,'0')},15 - i)),
    withTurnover({store_slug:'b',article:'ZERO'},0), withTurnover({store_slug:'b',article:'NEGATIVE'},-30),
    withTurnover({store_slug:'b',article:'UNKNOWN'},null)]
  network(url => url.pathname === turnoverPath ? turnovers([...items].reverse()) : url.pathname === contextPath
    ? Response.json({ stores: ['a','b'].map(slug => ({slug,name:slug,marketplaces:['YANDEX MARKET']})) }) : undefined)

  // When
  open()
  await table().findByRole('button', { name: 'HIGH' })

  // Then
  expect(productKeys().slice(0,4)).toEqual([['a','HIGH'],['a','A-TIE'],['a','B-TIE'],['b','A-TIE']])
  expect(productKeys().at(-1)).toEqual(['b','ZERO'])
  expect(turnoverValues().at(-1)).toBe('0,00 ₽')
  expect(cell('Итого · 22','ТО, ₽')).toBe('560,00 ₽')

  // When
  fireEvent.click(screen.getByRole('button', { name: 'Следующая страница' }))

  // Then
  expect(productTitles()).toEqual(['NEGATIVE','UNKNOWN'])
  expect(turnoverValues()).toEqual(['-30,00 ₽','—'])
  expect(cell('Итого · 22','ТО, ₽')).toBe('560,00 ₽')

  // When
  fireEvent.change(screen.getByRole('combobox', { name: 'Магазин' }), {target:{value:'b'}})

  // Then
  expect(turnoverValues()).toEqual(['90,00 ₽','0,00 ₽','-30,00 ₽','—'])
  expect(cell('Итого · 4','ТО, ₽')).toBe('60,00 ₽')
})

// allureid: 147a4448-76c1-4a48-bd35-7e7c0ab0e16a
it('сбрасывает пользовательскую сортировку к ТО и сохраняет порядок со скрытым ТО', async () => {
  // Given
  const items = ['A','B','C'].map((article, index) => ({...a, article, economics_7d: {
    turnover: 300 - 100 * index, margin: [20,-5,45][index],
  }}))
  network(url => url.pathname === turnoverPath ? turnovers([...items].reverse()) :
    url.pathname === calculationPath ? calculated(items) : undefined)
  open()
  await table().findByRole('button', {name:'A'})
  const sorter = screen.getByRole('button', {name:'Сортировка · Маржа, ₽', exact:true})

  // When
  expect(productTitles()).toEqual(['A','B','C'])
  for (const order of [['C','A','B'], ['B','A','C'], ['A','B','C']]) {
    fireEvent.click(sorter)
    expect(productTitles()).toEqual(order)
  }
  fireEvent.click(screen.getByRole('button', {name:'Колонки'}))
  fireEvent.click(screen.getByRole('button', {name:'Показатели · Экономика за период'}))
  const toggle = screen.getByRole('checkbox', {name:'ТО, ₽',exact:true})
  fireEvent.click(toggle)
  expect(table().queryByRole('columnheader', {name:'ТО, ₽',exact:true})).toBeNull()
  expect(productTitles()).toEqual(['A','B','C'])
  fireEvent.click(toggle)

  // Then
  expect(turnoverValues()).toEqual(['300,00 ₽','200,00 ₽','100,00 ₽'])
  expect(cell('Итого · 3','ТО, ₽')).toBe('600,00 ₽')
})

// allureid: 48b658a8-2acd-4bb3-b5b7-0df129052f5c
it('включает действия по готовым колонкам и ждёт исходные данные для поиска', async () => {
  // Given
  const catalog = pending(), metrics = pending()
  network(url => url.pathname === turnoverPath ? turnovers([withTurnover(a,40),withTurnover(b,60)]) :
    url.pathname === catalogPath ? catalog.response : url.pathname === calculationPath ? metrics.response : undefined)
  open()
  await waitFor(() => expect(turnoverValues()).toHaveLength(2))

  // Then
  for (const action of ['Сортировка','Фильтр']) {
    expect(screen.getByRole('button',{name:action + ' · ТО, ₽',exact:true})).toHaveProperty('disabled',false)
    for (const field of ['Товар','Маржа, ₽'])
      expect(screen.getByRole('button',{name:action + ' · ' + field,exact:true})).toHaveProperty('disabled',true)
  }

  // When
  fireEvent.change(screen.getByRole('searchbox'), {target:{value:'маяк'}})

  // Then
  expect(screen.queryByText(/Ничего не найдено/)).toBeNull()
  expect(yandexTable().querySelector('tbody td .economics-skeleton')).toBeTruthy()

  // When
  await catalog.finish(Response.json({products}))

  // Then
  expect(productTitles()).toEqual([aName])
  expect(screen.getByRole('button',{name:'Сортировка · Товар'})).toHaveProperty('disabled',false)
  await metrics.finish(calculated(calculations))
  fireEvent.change(screen.getByRole('searchbox'), {target:{value:'нет такого товара'}})
  expect(table().getByRole('cell',{name:/Ничего не найдено/})).toBeTruthy()
})

// allureid: 965b4872-a58c-400f-9fed-5ad3e5848922
it('ждёт расчёт для выбранного сегмента', async () => {
  // Given
  const metrics = pending()
  const requests = network(url => url.pathname === turnoverPath ? turnovers([withTurnover(a,100),withTurnover(b,40)]) :
    url.pathname === calculationPath ? metrics.response : undefined)
  open()
  await table().findByRole('button', {name:aName})

  // When
  fireEvent.click(screen.getByRole('button',{name:'Товары в минус'}))

  // Then
  expect(screen.queryByText(/Ничего не найдено/)).toBeNull()
  await metrics.finish(calculated([{...a,economics_7d:{margin:50}},{...b,economics_7d:{margin:-15}}]))
  expect(productTitles()).toEqual([bName])
  expect(cell('Итого · 1','ТО, ₽')).toBe('40,00 ₽')
  fireEvent.click(screen.getByRole('button',{name:'Все',exact:true}))
  expect(productTitles()).toEqual([aName,bName])
  expect(cell('Итого · 2','ТО, ₽')).toBe('140,00 ₽')
  expect(requests).toHaveBeenCalledTimes(6)
})

// allureid: faafb3f3-5f77-4780-823a-8d3bdba04bdd
it('открывает товар из поставки одним запросом с точным артикулом', async () => {
  // Given
  const requests = network(url => {
    if (url.pathname === turnoverPath) return turnovers([a])
    if (url.pathname === catalogPath) return Response.json({products:[{...b, name:bName}]})
    if (url.pathname === base + '/stock') return Response.json({stock:[{...a,inbound:5}]})
    if (addressed(url)) return calculated([{...a,ym_economics:{...detail(),values:{purchase_price:500,fulfillment_cost:25}}}])
  })
  open()
  const urls = () => requests.mock.calls.map(([path]) => new URL(path,'https://ui.test'))
  const item = await table().findByRole('button',{name:a.article,exact:true})
  expect(cell(a.article.replace('+','\\+'),'В пути на склады FBO')).toBe('5')
  expect(productTitles()).toEqual([a.article])
  expect(urls().filter(addressed)).toHaveLength(0)

  // When
  fireEvent.click(item)
  const drawer = within(screen.getByRole('complementary',{name:a.article}))
  fireEvent.click(drawer.getByRole('tab',{name:'Параметры 1С'}))

  // Then
  expect(await drawer.findByText(/^500,00\s₽$/)).toBeTruthy()
  expect(drawer.getByText(/^25,00\s₽$/)).toBeTruthy()
  const [detailUrl] = urls().filter(addressed)
  expect(Object.fromEntries(detailUrl.searchParams)).toEqual({store:a.store_slug,article:a.article,period_days:'7'})
  expect(urls().filter(addressed)).toHaveLength(1)
})

// allureid: beef1e94-d7c4-48cc-97c9-fc2df24b3efb
it('после смены периода отбрасывает поздние ТО и расчёт прежнего периода', async () => {
  // Given
  const oldMetrics = pending(), oldTurnover = pending()
  const c = {...a, article:'C', economics_7d:{turnover:300,margin:30}}
  const requests = network(url => {
    if (url.pathname !== turnoverPath && url.pathname !== calculationPath) return undefined
    if (url.searchParams.get('period_days') === '14') return url.pathname === turnoverPath ? oldTurnover.response : oldMetrics.response
    const items = url.searchParams.has('date_from') ? [c] : [withTurnover(a,70)]
    return url.pathname === turnoverPath ? turnovers(items,url.searchParams) : calculated(items,url.searchParams)
  })
  open()
  await table().findByRole('button',{name:aName})

  // When
  choosePeriod('14')
  await waitFor(() => expect(requests).toHaveBeenCalledTimes(8))

  // Then
  expect(yandexTable().querySelector('tbody td .economics-skeleton')).toBeTruthy()
  expect(productTitles()).toEqual([])

  // When
  fireEvent.click(screen.getByRole('button',{name:'К диапазону октября'}))
  await table().findByRole('button',{name:'C',exact:true})
  await oldMetrics.finish(calculated([{...b,economics_7d:{margin:14}}]))
  await oldTurnover.finish(turnovers([withTurnover(b,140)]))

  // Then
  expect(productTitles()).toEqual(['C'])
  expect(cell('Итого · 1','ТО, ₽')).toBe('300,00 ₽')
  expect(yandexTable().querySelector('tbody [data-value-column="actual:1"]')?.textContent).toBe('30,00 ₽')
  const urls = requests.mock.calls.map(([path]) => new URL(path,'https://ui.test'))
  expect(urls.filter(url => [catalogPath,base + '/stock',contextPath].includes(url.pathname))).toHaveLength(3)
  expect(urls.filter(url => url.pathname === turnoverPath).map(url => Object.fromEntries(url.searchParams))).toEqual([
    {period_days:'7',scope:'unit_economics'},{period_days:'14',scope:'unit_economics'},
    {date_from:'2026-10-01',date_to:'2026-10-03',scope:'unit_economics'},
  ])
})

// allureid: de8707af-87a6-4d26-99ac-9bb2b04d1a8e
it('после пустого ТО показывает пустую таблицу даже при ожидающих расчётах', async () => {
  // Given
  const amounts = pending(), metrics = pending()
  network(url => url.pathname === turnoverPath ? amounts.response : url.pathname === calculationPath ? metrics.response : undefined)
  open()

  // When
  await amounts.finish(turnovers([]))

  // Then
  expect(table().getByRole('cell',{name:/Ничего не найдено/})).toBeTruthy()
  expect(screen.queryByRole('alert')).toBeNull()
  expect(productTitles()).toEqual([])
  expect(table().queryByRole('status')).toBeNull()
  expect(screen.getByRole('button',{name:'Следующая страница'})).toHaveProperty('disabled',true)
  await metrics.finish(calculated([a]))
  expect(productTitles()).toEqual([])
})

// allureid: 2a0ffd9a-4bb0-4b01-8e2d-c7278560fa36
it('одной кнопкой повторяет каталог и склад после двух отказов', async () => {
  // Given
  const firstCatalog = pending(), firstStock = pending(), nextCatalog = pending(), nextStock = pending()
  let catalogCalls = 0, stockCalls = 0
  const requests = network(url => {
    if (url.pathname === turnoverPath) return turnovers([withTurnover(a,90)])
    if (url.pathname === catalogPath) return (++catalogCalls === 1 ? firstCatalog : nextCatalog).response
    if (url.pathname === base + '/stock') return (++stockCalls === 1 ? firstStock : nextStock).response
    if (url.pathname === calculationPath) return calculated([{...a,economics_7d:{margin:15}}])
  })
  open()
  await waitFor(() => expect(turnoverValues()).toEqual(['90,00 ₽']))

  // When
  await firstCatalog.finish(apiFailure(500))
  await firstStock.finish(apiFailure(500))

  // Then
  expect(screen.queryByRole('table')).toBeNull()
  const retry = within(screen.getByRole('alert')).getByRole('button',{name:'Повторить'})

  // When
  fireEvent.click(retry)

  // Then
  expect(screen.queryByRole('table')).toBeNull()
  await nextCatalog.finish(Response.json({products}))
  expect(screen.queryByRole('table')).toBeNull()
  expect(screen.getByRole('button', { name: 'Повторить' }).hasAttribute('disabled')).toBe(true)
  await nextStock.finish(Response.json({stock:[{...a,total:4}]}))
  expect(turnoverValues()).toEqual(['90,00 ₽'])
  expect(yandexTable().querySelector('tbody [data-value-column="actual:1"]')?.textContent).toBe('15,00 ₽')
  expect(cell(aName,'Всего')).toBe('4')
  expect(requests.mock.calls.slice(6).map(([path]) => path)).toEqual([catalogPath,base + '/stock'])
  expect(screen.queryByRole('alert')).toBeNull()
})

function showCalculation(item: Calculation, target = page) {
  network(url => url.pathname === calculationPath ? calculated([item], url.searchParams) :
    url.pathname === turnoverPath ? turnovers([item], url.searchParams) : undefined)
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
    if (url.pathname === catalogPath && prices.buyer_estimated) {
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
  const zero = card().getByRole('row', { name: /01\.10\.2026/ })
  expect(within(zero).getAllByRole('cell').at(-1)?.textContent).toBe('0,00 ₽')
  const missing = card().getByRole('row', { name: /02\.10\.2026/ })
  expect(within(missing).getAllByRole('cell').at(-1)?.textContent).toBe('—')
  expect(within(missing).getByTitle(gap)).toBeTruthy()
  fireEvent.click(card().getByRole('tab', { name: 'Параметры 1С' }))
  expect(card().getByText('01.10.2026 — 03.10.2026')).toBeTruthy()
  expect(card().getByText('2 / 3')).toBeTruthy()
  expect(card().getByText('70%')).toBeTruthy()
  const paths = requests.mock.calls.map(([path]) => new URL(path, 'https://ui.example.test'))
  const [request] = paths.filter(addressed)
  expect(Object.fromEntries(request.searchParams)).toEqual({ date_from: '2026-10-01', date_to: '2026-10-03',
    store: a.store_slug, article: a.article })
  expect(paths.filter(url => [catalogPath, base + '/stock'].includes(url.pathname))).toHaveLength(2)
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
  expect(paths.filter(path => path === catalogPath)).toHaveLength(1)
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
  expect(requests.mock.calls.filter(([path]) => path.startsWith(base) || path === catalogPath)).toHaveLength(3)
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
    if (url.pathname === turnoverPath) return turnovers(items.map((item, index) => withTurnover(item, items.length - index)))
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
  network(url => url.pathname === calculationPath ? calculated([item, calculations[2]]) :
    url.pathname === turnoverPath ? turnovers([item, calculations[2]]) : undefined)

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
  expect(requests.mock.calls.filter(([path]) => path === catalogPath || path === base + '/stock')).toHaveLength(2)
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
    ? url.searchParams.get('period_days') === '14' ? old.response : periodData(url)
    : url.pathname === turnoverPath ? turnovers([a], url.searchParams) : undefined)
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
  expect([...chart.querySelectorAll('.ue1c-chart-y')].map(tick => tick.textContent)).toEqual(['100%', '75%', '50%', '25%', '0%'])
  expect([...chart.querySelectorAll('.ue1c-chart-x')].map(tick => tick.textContent)).toEqual(['01.10.2026', '03.10.2026'])
  const zero = within(chart).getByLabelText('02.10.2026 · Заказы: 0')
  expect(zero.getAttribute('tabindex')).toBe('0')
  fireEvent.focus(zero)
  const tip = screen.getByRole('tooltip')
  expect(chart.getAttribute('aria-describedby')).toBe(tip.id)
  expect(tip.textContent).toContain('02.10.2026')
  expect(tip.textContent).toContain('неполные данные')
  fireEvent.keyDown(zero, { key: 'ArrowRight' })
  expect(screen.getByRole('tooltip').textContent).toContain('03.10.2026')
  fireEvent.keyDown(zero, { key: 'Escape' })
  expect(screen.queryByRole('tooltip')).toBeNull()
  const parameters = card().getByRole('button', { name: 'Настройки графика' })
  expect(parameters.getAttribute('aria-expanded')).toBe('false')
  fireEvent.click(parameters)
  expect(card().getByRole('checkbox', { name: 'Выкупы, расчёт' })).toBeTruthy()
  expect(chart.querySelector('path.is-margin')?.getAttribute('d')).not.toContain('L')
  expect(within(chart).queryByLabelText(/03.10.2026 · Реклама/)).toBeNull()
  fireEvent.click(card().getByText('История по дням'))
  const row = card().getByRole('row', { name: /02\.10\.2026/ })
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
  expect(requests.mock.calls.filter(([path]) => path === catalogPath)).toHaveLength(1)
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
  const calls = network(url => url.pathname === turnoverPath ? delayed.response : undefined)
  open()
  const queries = () => calls.mock.calls.filter(([path]) => path.startsWith(calculationPath)).map(([path]) => path.split('?')[1])
  async function ready() {
    await delayed.finish(Response.json({ ok: true, turnovers: [], period_days: 7, period_mode: 'preset',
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


const savedComment = { ...a, text: 'План' }
const commentsJson = (...comments: typeof savedComment[]) => Response.json({ comments })

function commentsNetwork(override?: (options?: RequestInit) => Response | Promise<Response> | undefined) {
  return network((url, options) => url.pathname === commentsPath
    ? override?.(options) ?? commentsJson(savedComment, { ...b, text: 'Мята' })
    : undefined)
}

const editor = (name = aName) => within(screen.getByRole('row', { name: new RegExp(name) })).getByRole('textbox')
const sortedProducts = () => [...yandexTable().querySelectorAll('tbody .ue1c-product-name')].map(button => button.textContent)
const commentButton = (action: string) => screen.getByRole<HTMLButtonElement>('button', { name: action + ' · Комментарии' })
const commentCalls = (calls: ReturnType<typeof network>) => calls.mock.calls.filter(([path]) => path === commentsPath)

function editComment(text: string) {
  fireEvent.change(editor(), { target: { value: text } })
  fireEvent.blur(editor())
}

function commentMenu() {
  vi.stubGlobal('OzonTableLayout', { anchorFilter: vi.fn() })
  const button = commentButton('Фильтр')
  const popover = document.getElementById(button.getAttribute('popovertarget')!)!
  let visible = true
  const matches = popover.matches.bind(popover)
  popover.matches = selector => selector === ':popover-open' ? visible : matches(selector)
  popover.hidePopover = () => {
    visible = false
    fireEvent(popover, new Event('toggle'))
  }
  fireEvent.click(button)
  fireEvent(popover, new Event('toggle'))
  return within(popover)
}

function filterComment(text: string) {
  const menu = commentMenu()
  fireEvent.click(menu.getByText('Сбросить'))
  fireEvent.click(menu.getByLabelText(text))
  fireEvent.click(menu.getByText('OK'))
}

// allureid: cceaeec3-a195-40e7-8e19-b0f193652304
it('F01 · таблица появляется до GET комментариев и ждёт его для редактирования', async () => {
  // Given
  const loading = pending()
  const calls = commentsNetwork(() => loading.response)

  // When
  open()
  await screen.findByText(aName)

  // Then
  expect(commentCalls(calls)).toHaveLength(1)
  expect(commentButton('Сортировка').disabled).toBe(true)
  expect(commentButton('Фильтр').disabled).toBe(true)
  expect(screen.queryByRole('textbox', { name: /комментарий/i })).toBeNull()
  await loading.finish(commentsJson(savedComment, { ...b, text: 'Юг' }))
  expect(editor()).toHaveProperty('value', 'План')
  expect(editor(bName)).toHaveProperty('value', 'Юг')
  expect(commentButton('Фильтр').disabled).toBe(false)
})

// allureid: 2131adf9-118d-4688-9380-95eeb9aa39f9
it('F02 · ошибка комментариев оставляет таблицу и повторяет только GET комментариев', async () => {
  // Given
  let attempts = 0
  const calls = commentsNetwork(() => ++attempts === 1 ? apiFailure(500) : commentsJson(savedComment))
  open()
  await screen.findByText(aName)
  const retry = await screen.findByRole('button', { name: 'Повторить' })
  const before = calls.mock.calls.length

  // When
  fireEvent.click(retry)

  // Then
  await screen.findByDisplayValue('План')
  expect(calls.mock.calls.slice(before).map(([path]) => path)).toEqual([commentsPath])
  expect(commentButton('Фильтр').disabled).toBe(false)
})

// allureid: ac7aef31-daf0-4655-8fc1-7a6e4095211d
it('F03 · период, пагинация и локальный поиск используют уже загруженные комментарии', async () => {
  // Given
  const rows = [withTurnover(a, 100), ...calculations.slice(1),
    ...Array.from({ length: 22 }, (_, i) => ({ ...a, article: 'SKU-extra-' + i }))]
  const calls = network(url => {
    if (url.pathname === turnoverPath) return turnovers(rows, url.searchParams)
    if (url.pathname === commentsPath) return commentsJson(savedComment)
  })
  const user = userEvent.setup()
  open()
  await screen.findByDisplayValue('План')

  // When
  await user.click(screen.getByRole('button', { name: 'Следующая страница' }))
  expect(screen.queryByDisplayValue('План')).toBeNull()
  await user.click(screen.getByRole('combobox', { name: 'Период экономики' }))
  await user.click(screen.getByRole('option', { name: '14 дней' }))
  fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'План' } })

  // Then
  await waitFor(() => expect(editor()).toHaveProperty('value', 'План'))
  expect(commentCalls(calls)).toHaveLength(1)
  expect(sortedProducts()).toEqual([aName])
})

// allureid: eb5b94ba-f1a1-45bf-992b-b39812240e94
it('F09 · очистка сохраняет пустую строку только после ответа PUT', async () => {
  // Given
  const waiting = pending()
  const calls = commentsNetwork(options => options?.method === 'PUT' ? waiting.response : undefined)
  open()
  await screen.findByDisplayValue('План')

  // When
  editComment('')

  // Then
  expect(JSON.parse(String(commentCalls(calls)[1]?.[1]?.body))).toEqual({ ...a, text: '' })
  filterComment('План')
  expect(sortedProducts()).toEqual([aName])
  await waiting.finish(Response.json({ ...a, text: '' }))
  expect(sortedProducts()).toEqual([])
  filterComment('(пусто)')
  expect(sortedProducts()).toContain(aName)
})

// allureid: 449ae333-6235-4234-9789-a5f7f4d5d915
it('F11 · завершение отменённого чтения не затирает новый комментарий', async () => {
  // Given
  const old = pending()
  let reads = 0
  const calls = commentsNetwork(options => options?.method === 'PUT'
    ? Response.json(JSON.parse(String(options.body)))
    : ++reads === 1 ? old.response : commentsJson(savedComment))
  open()
  await waitFor(() => expect(commentCalls(calls)).toHaveLength(1))
  const previous = commentCalls(calls)[0][1]?.signal
  fireEvent.click(screen.getByRole('button', { name: 'Другой раздел' }))
  fireEvent.click(screen.getByRole('button', { name: 'Назад' }))
  await screen.findByDisplayValue('План')

  // When
  editComment('Новый план')
  await waitFor(() => expect(editor()).toHaveProperty('disabled', false))
  await old.finish(commentsJson(savedComment))

  // Then
  expect(previous?.aborted).toBe(true)
  expect(editor()).toHaveProperty('value', 'Новый план')
  filterComment('Новый план')
  fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'Новый план' } })
  expect(sortedProducts()).toEqual([aName])
  expect(commentCalls(calls).filter(([, options]) => options?.method === 'PUT')).toHaveLength(1)
})

// allureid: e432dd90-37e9-485f-b5cd-eaf24b8f8ba1
it('F12 · ошибка PUT сохраняет черновик, повтор отправляет тот же текст', async () => {
  // Given
  const writes: unknown[] = []
  commentsNetwork(options => {
    if (options?.method !== 'PUT') return
    const record = JSON.parse(String(options.body))
    writes.push(record)
    return writes.length === 1 ? apiFailure(500) : Response.json(record)
  })
  open()
  await screen.findByDisplayValue('План')

  // When
  editComment('Новый план')
  await screen.findByRole('button', { name: 'Повторить' })
  leaveAndReturn()
  const retry = await screen.findByRole('button', { name: 'Повторить' })

  // Then
  expect(editor()).toHaveProperty('value', 'Новый план')
  filterComment('План')
  fireEvent.blur(editor())
  expect(writes).toEqual([{ ...a, text: 'Новый план' }])
  fireEvent.click(retry)
  await waitFor(() => expect(screen.queryByRole('alert')).toBeNull())
  filterComment('Новый план')
  expect(sortedProducts()).toEqual([aName])
  expect(writes).toEqual([{ ...a, text: 'Новый план' }, { ...a, text: 'Новый план' }])
})

// allureid: 47da4b06-79f1-419d-95e0-b50a65ed2682
it('F13 · повторный выход из поля во время записи не дублирует PUT', async () => {
  // Given
  const saving = pending()
  const calls = commentsNetwork(options => options?.method === 'PUT' ? saving.response : undefined)
  open()
  await screen.findByDisplayValue('План')

  // When
  editComment('Новый план')
  fireEvent.blur(editor())
  expect(editor()).toHaveProperty('disabled', true)
  await saving.finish(Response.json({ ...a, text: 'Новый план' }))
  fireEvent.blur(editor())

  // Then
  expect(editor()).toHaveProperty('value', 'Новый план')
  expect(commentCalls(calls).filter(([, options]) => options?.method === 'PUT')).toHaveLength(1)
})

// allureid: e54c7846-30c1-412b-970f-78c84c673c1b
it('F14 · ответ 401 при PUT запускает штатную проверку сессии', async () => {
  // Given
  useSession.setState({ session: { status: 'authenticated', profile: {
    id: 2, full_name: 'Сотрудник', first_store_slug: 's',
  } } })
  const calls = network((url, options) => {
    if (url.pathname === '/api/auth/session') return Response.json({ detail: 'auth_required' }, { status: 401 })
    if (url.pathname === commentsPath) {
      return options?.method === 'PUT'
        ? Response.json({ ok: false, error: 'Требуется вход в систему' }, { status: 401 })
        : commentsJson(savedComment)
    }
  })
  open()
  await screen.findByDisplayValue('План')

  // When
  editComment('Новый план')

  // Then
  await waitFor(() => expect(useSession.getState().session.status).toBe('anonymous'))
  expect(calls.mock.calls.filter(([path]) => path === '/api/auth/session')).toHaveLength(1)
  expect(commentCalls(calls).filter(([, options]) => options?.method === 'PUT')).toHaveLength(1)
  expect(commentMenu().getByLabelText('План')).toBeTruthy()
})

// allureid: 9b5496bc-fb3f-42cf-90d1-cc514ba58937
it('F15 · фильтр отличает сохранённые значения и объединяет пустые', async () => {
  // Given
  const extra = { ...a, article: 'SKU-EXTRA' }
  const calls = network(url => {
    if (url.pathname === turnoverPath) return turnovers([...calculations, extra], url.searchParams)
    if (url.pathname === catalogPath) return Response.json({ products: [...products, { ...extra, name: 'Ещё товар' }] })
    if (url.pathname === commentsPath) return commentsJson({ ...a, text: 'Альфа' }, { ...b, text: '' },
      { ...extra, text: 'Бета' })
  })
  open()
  await screen.findByDisplayValue('Альфа')

  // When
  const menu = commentMenu()
  for (const label of ['Альфа', 'Бета', '(пусто)']) expect(menu.getByLabelText(label)).toBeTruthy()
  fireEvent.click(menu.getByText('Отмена'))
  filterComment('Альфа')
  expect(sortedProducts()).toEqual([aName])
  filterComment('(пусто)')

  // Then
  expect(sortedProducts()).toEqual(expect.arrayContaining([bName, inboundName]))
  expect(sortedProducts()).toHaveLength(2)
  expect(commentCalls(calls)).toHaveLength(1)
})

// allureid: 1d31cb1d-a923-4347-854a-fd6349f0ac53
it('F16 · сортировка обновляется после ответа PUT', async () => {
  // Given
  const waiting = pending()
  const calls = commentsNetwork(options => options?.method === 'PUT' ? waiting.response
    : commentsJson({ ...a, text: 'Альфа' }, { ...b, text: 'Мята' }))
  open()
  await screen.findByDisplayValue('Альфа')
  const sort = commentButton('Сортировка')
  fireEvent.click(sort)
  if (sort.closest('th')?.getAttribute('aria-sort') === 'descending') fireEvent.click(sort)
  const order = () => sortedProducts().filter(name => name === aName || name === bName)
  const before = calls.mock.calls.length

  // When
  expect(order()).toEqual([aName, bName])
  fireEvent.change(editor(), { target: { value: 'Янтарь' } })
  expect(order()).toEqual([aName, bName])
  fireEvent.blur(editor())
  expect(order()).toEqual([aName, bName])
  await waiting.finish(Response.json({ ...a, text: 'Янтарь' }))

  // Then
  expect(order()).toEqual([bName, aName])
  expect(calls.mock.calls.slice(before).map(([path, options]) => [path, options?.method])).toEqual([[commentsPath, 'PUT']])
})

// allureid: 50384d04-9e04-4f6f-9cf7-b7cccd29f787
it('F17 · поиск находит подтверждённый текст и не обращается к серверу', async () => {
  // Given
  const waiting = pending()
  const calls = commentsNetwork(options => options?.method === 'PUT' ? waiting.response
    : commentsJson({ ...a, text: 'редкиймаркер' }))
  open()
  await screen.findByDisplayValue('редкиймаркер')
  await screen.findByRole('button', { name: aName })
  const before = calls.mock.calls.length
  const search = screen.getByRole('searchbox')

  // When
  fireEvent.change(search, { target: { value: 'редкиймаркер' } })
  expect(sortedProducts()).toEqual([aName])
  editComment('новыймаркер')
  expect(sortedProducts()).toEqual([aName])
  await waiting.finish(Response.json({ ...a, text: 'новыймаркер' }))

  // Then
  expect(sortedProducts()).toEqual([])
  expect(screen.getByText('Комментарий сохранён')).toBeTruthy()
  fireEvent.change(search, { target: { value: 'новыймаркер' } })
  expect(sortedProducts()).toEqual([aName])
  expect(calls.mock.calls.slice(before).map(([path, options]) => [path, options?.method])).toEqual([[commentsPath, 'PUT']])
})

function leaveAndReturn() {
  fireEvent.click(screen.getByRole('button', { name: 'Другой раздел' }))
  fireEvent.click(screen.getByRole('button', { name: 'Назад' }))
}

// allureid: 27afc702-96c8-4e31-b292-40d20bf860de
it('F21 · сохранение продолжается при переходе между разделами', async () => {
  // Given
  const saving = pending()
  const calls = commentsNetwork(options => options?.method === 'PUT' ? saving.response : undefined)
  open()
  await screen.findByDisplayValue('План')

  // When
  fireEvent.change(editor(), { target: { value: 'Новый' } })
  expect(commentCalls(calls)).toHaveLength(1)
  editComment('Новый план')
  leaveAndReturn()

  // Then
  const writes = commentCalls(calls).filter(([, options]) => options?.method === 'PUT')
  expect(writes).toHaveLength(1)
  expect(JSON.parse(String(writes[0][1]?.body))).toEqual({ ...a, text: 'Новый план' })
  expect(writes[0][1]?.signal?.aborted).toBe(false)
  expect(await screen.findByDisplayValue('Новый план')).toHaveProperty('disabled', true)
  await saving.finish(Response.json({ ...a, text: 'Новый план' }))
  expect(editor()).toHaveProperty('value', 'Новый план')
  expect(screen.getByText('Комментарий сохранён')).toBeTruthy()
})

// allureid: 6926ffda-c803-4697-8fa9-8c25998b3db6
it('F22 · поиск ждёт комментарии при отсутствии совпадений', async () => {
  // Given
  const loading = pending()
  commentsNetwork(() => loading.response)
  open()
  await screen.findByRole('button', { name: aName })

  // When
  fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'редкиймаркер' } })

  // Then
  expect(screen.queryByText(/Ничего не найдено/)).toBeNull()
  expect(yandexTable().querySelector('tbody .economics-skeleton')).toBeTruthy()
  await loading.finish(commentsJson({ ...a, text: 'редкиймаркер' }))
  expect(sortedProducts()).toEqual([aName])
})

// allureid: d957761e-7dc5-4c24-b973-6fd8a3c2938a
it('F23 · поздний результат записи изолирован от следующей сессии', async () => {
  // Given
  const saving = pending()
  commentsNetwork(options => options?.method === 'PUT' ? saving.response : undefined)
  const session = open()
  await screen.findByDisplayValue('План')
  editComment('Первый пользователь')

  // When
  session.switchUser(2)
  expect(await screen.findByDisplayValue('План')).toHaveProperty('disabled', false)
  await saving.finish(Response.json({ ...a, text: 'Первый пользователь' }))

  // Then
  expect(editor()).toHaveProperty('value', 'План')
  expect(screen.queryByText('Комментарий сохранён')).toBeNull()
})
