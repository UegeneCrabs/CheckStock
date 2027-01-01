import { checkRange, choosePeriod } from '../fixtures/period'
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, expect, it, vi } from 'vitest'
import { useSession } from '../../src/auth/session'
import OzonEconomics from '../../src/ozon/OzonEconomics'
import { resetOzon, updateResource } from '../../src/ozon/store'
import { pending } from '../fixtures/yandex-economics'
import { requestPath } from '../fixtures/request-path'
import { day, marginProduct, prior, tableMetric } from '../fixtures/ozon-margin.mjs'
import { storageApi } from '../fixtures/ozon-storage.mjs'
import '../../../static/economics/ozon/history-bars.js'
import '../../../static/economics/ozon/report-updates.js'

const a = {store_slug:'north', store_name:'Север', article:'SKU-01', id:'1', name:'Лампа А',
  rating:4, reviews_count:7, is_new:true, sales_days:4, data_issues:[{detail:'Нет закупки'}],
  current_economics:{}, economics_7d:{turnover:100, margin:-5, roi:-5}, period_issues:[],
  advertising:{drr:11}, tag_data:{status:'Мало',code:'X7'},
  stock:{fbs:1,fbo:2,fulfillment:3,fulfillment_locations:[{name:'Север',quantity:3}],inbound:5,inbound_partial:true}}
const b = {...a, store_slug:'south', store_name:'Юг', id:'2', name:'Лампа Б',
  economics_7d:{turnover:10,margin:null,roi:0}, advertising:{drr:12}}
const c = {...a, id:'3', article:'C', name:'Стол', economics_7d:{turnover:20,margin:0,roi:null}, advertising:{drr:18}}
const note = {store_slug:'north',article:'SKU-01',text:'План'}
const json = (products: unknown[]) => Response.json({products})
const failed = () => Response.json({}, {status:500})
const body = () => document.querySelector('tbody')!
const table = () => screen.getByRole('table', { name: 'Товары Ozon' })
const totals = () => document.querySelector('.ue1c-totals-row')!
const field = () => document.querySelector('tbody textarea') as HTMLTextAreaElement
const setUser = (id: number) => useSession.setState({session:{status:'authenticated', profile:{id,full_name:'Тест',first_store_slug:null}}})

function open(override?: (path: string, init?: RequestInit) => Response | Promise<Response> | undefined, route = '/') {
  setUser(42)
  vi.stubGlobal('OzonTableLayout',{anchorFilter:vi.fn()})
  vi.stubGlobal('OzonReportUpdates', {watch: vi.fn()})
  const calls: string[] = []
  vi.stubGlobal('fetch', async (input: string, init?: RequestInit) => {
    const path = requestPath(input)
    calls.push((init?.method ?? 'GET') + ' ' + path)
    const result = override?.(path, init)
    if (result) return result
    if (path.endsWith('/context')) return Response.json({economics_preview:true,
      stores:['north','south'].map(slug => ({slug,name:slug,marketplaces:['OZON']}))})
    if (path.endsWith('/OZON')) return Response.json({comments:[note]})
    if (/\/(catalog|metrics)\?/.test(path)) return json([a,b])
    throw new Error(path)
  })
  render(<MemoryRouter initialEntries={[route]}><OzonEconomics userId={42} /></MemoryRouter>)
  return calls
}

afterEach(() => {
  for (const id of [42,43]) localStorage.removeItem(prefKey+id)
  cleanup()
  resetOzon()
  vi.unstubAllGlobals()
})

// JSDOM не открывает нативный popover по нажатию на кнопку.
function menuFor(label:string) {
  const button = document.querySelector<HTMLButtonElement>('button[aria-label="Фильтр · ' + label + '"]')!
  expect(button.disabled).toBe(false)
  const menu = document.getElementById(button.getAttribute('popovertarget')!)!
  let open = true
  const matches = menu.matches.bind(menu)
  menu.matches = selector => selector === ':popover-open' ? open : matches(selector)
  menu.hidePopover = () => {
    open = false
    fireEvent(menu,new Event('toggle'))
  }
  fireEvent.click(button)
  fireEvent(menu,new Event('toggle'))
  return within(menu)
}

function optionsFor(label:string,values:string[]) {
  const menu = menuFor(label)
  expect(menu.getAllByRole('checkbox').map(input => input.parentElement?.textContent)).toEqual(values)
  fireEvent.click(menu.getByText('Отмена'))
}

function selectComment(text:string) {
  const menu = menuFor('Комментарии')
  fireEvent.click(menu.getByText('Сбросить'))
  fireEvent.click(menu.getByLabelText(text))
  fireEvent.click(menu.getByText('OK'))
}

function available(label:string,ready:boolean) {
  for (const action of ['Сортировка','Фильтр']) {
    expect(document.querySelector('[aria-label="' + action + ' · ' + label + '"]')).toHaveProperty('disabled',!ready)
  }
}

// allureid: 13d43b28-d1e8-4e61-ac9d-9abcd4d6c998
it('показывает заголовки и шиммеры внутри ячеек до контекста и первых товаров', async () => {
  // Given
  const context = pending(), catalog = pending(), metrics = pending(), comments = pending()
  const calls = open(path => path.endsWith('/context') ? context.response : path.includes('catalog?') ? catalog.response
    : path.includes('metrics?') ? metrics.response : comments.response)

  // Then
  expect(within(table()).getByRole('columnheader', { name: 'Товар' })).toBeTruthy()
  expect(table().querySelector('tbody td .economics-skeleton')).toBeTruthy()
  expect(screen.queryByRole('button', { name: a.name })).toBeNull()
  expect(calls).toEqual(['GET /static/checkstock-ui/api/ui/context'])

  // When
  await context.finish(Response.json({ economics_preview: true, stores: [] }))

  // Then
  expect(table().querySelector('tbody td .economics-skeleton')).toBeTruthy()
  expect(document.querySelector('.ue1c-load-state')).toBeNull()
  expect(calls).toHaveLength(4)

  // When
  await catalog.finish(json([a]))
  await metrics.finish(json([a]))
  await comments.finish(Response.json({ comments: [note] }))

  // Then
  expect(within(table()).getByRole('button', { name: a.name })).toBeTruthy()
  expect(within(table()).getByDisplayValue('План')).toBeTruthy()
  expect(table().querySelector('.economics-skeleton')).toBeNull()
})

// allureid: 830781a5-1c69-4b2c-a54e-29abcaf03cb0
it('прекращает загрузку таблицы при отсутствии доступа к предпросмотру', async () => {
  // Given
  const context = pending()

  // When
  const calls = open(path => path.endsWith('/context') ? context.response : undefined)
  await context.finish(Response.json({ economics_preview: false, stores: [] }))

  // Then
  expect(screen.getByRole('heading', { name: 'Раздел Ozon в разработке' })).toBeTruthy()
  expect(screen.queryByRole('table')).toBeNull()
  expect(calls).toEqual(['GET /static/checkstock-ui/api/ui/context'])
})

// allureid: c863b7bc-002e-4f7c-9e35-719d57888249
it('после ошибки контекста повторяет только контекст до разрешения', async () => {
  // Given
  const context = pending()
  let attempts = 0
  const calls = open(path => path.endsWith('/context') ? (++attempts === 1 ? failed() : context.response) : undefined)

  // When
  const alert = await screen.findByRole('alert')

  // Then
  expect(screen.queryByRole('table')).toBeNull()
  expect(calls).toHaveLength(1)

  // When
  fireEvent.click(within(alert).getByRole('button', { name: 'Повторить' }))

  // Then
  expect(table().querySelector('tbody td .economics-skeleton')).toBeTruthy()
  expect(calls).toEqual(Array(2).fill('GET /static/checkstock-ui/api/ui/context'))
  await context.finish(Response.json({ economics_preview: true, stores: [] }))
  expect(await within(table()).findByRole('button', { name: a.name })).toBeTruthy()
  expect(calls).toHaveLength(5)
})

// allureid: d733b989-57fd-4180-b4a7-6cb5cbf447ac
it('одним действием повторяет два неудачных чтения после готового каталога', async () => {
  // Given
  const firstMetrics = pending(), firstComments = pending(), metrics = pending(), comments = pending()
  let metricCount = 0, commentCount = 0
  const calls = open(path => path.includes('metrics?') ? (++metricCount === 1 ? firstMetrics : metrics).response :
    path.endsWith('/OZON') ? (++commentCount === 1 ? firstComments : comments).response : undefined)
  await screen.findByRole('button',{name:a.name})

  // When
  await firstMetrics.finish(failed())
  await firstComments.finish(failed())

  // Then
  expect(screen.queryByRole('table')).toBeNull()
  const retryBoth = within(screen.getByRole('alert')).getByRole('button',{name:'Повторить'})
  const before = calls.length

  // When
  fireEvent.click(retryBoth)

  // Then
  expect(calls.slice(before)).toEqual([calls.find(path => path.includes('metrics?')),calls.find(path => path.endsWith('/OZON'))])
  expect(within(table()).getByRole('button',{name:a.name})).toBeTruthy()
  expect(body().querySelector('[data-value-column="4"] .economics-skeleton')).toBeTruthy()
  expect(body().querySelector('.ue1c-col-comments .economics-skeleton')).toBeTruthy()
  await comments.finish(Response.json({comments:[note]}))
  expect(field().value).toBe('План')
  await metrics.finish(json([a]))
  expect(body().querySelector('[data-value-column="4"]')?.textContent).toBe('100')
  expect(calls).toHaveLength(6)
})

// allureid: e0b475b8-38eb-4e57-a4c3-36324cbb79d2
it('каталог и комментарии доступны до показателей', async () => {
  // Given
  const metrics = pending(), comments = pending(), catalog = pending()
  open(path => path.includes('metrics?') ? metrics.response : path.includes('catalog?') ? catalog.response :
    path.endsWith('OZON') ? comments.response : undefined)
  await screen.findByRole('status', { name: 'Загружаем товары Ozon…' })
  expect(screen.queryByText(/Ничего не найдено/)).toBeNull()
  // When
  available('Товар',false)
  await catalog.finish(json([a,b]))
  available('Товар',true)
  available('Комментарии',false)
  available('ТО, ₽',false)
  expect(body().rows).toHaveLength(2)
  expect((screen.getAllByLabelText('Сортировка · ТО, ₽')[0] as HTMLButtonElement).disabled).toBe(true)
  optionsFor('Товар',[a.name,b.name])
  await comments.finish(Response.json({comments:[{...note,store_slug:'south',text:'Юг'}]}))
  optionsFor('Комментарии',['Юг','(пусто)'])
  available('Комментарии',true)
  expect(field().disabled).toBe(false)
  await metrics.finish(json([b]))
  expect(field().value).toBe('Юг')
  // Then
  expect(body().rows).toHaveLength(1)
  expect(body().textContent).toContain('Лампа Б')
  expect((screen.getAllByLabelText('Сортировка · ТО, ₽')[0] as HTMLButtonElement).disabled).toBe(false)
  expect(totals().textContent).toContain('Итого · 1')
})

// allureid: cb6d82d4-19a9-4074-aac4-0bf9917fef3d
it('поздний каталог не заменяет строки из метрик', async () => {
  // Given
  const catalog = pending(), comments = pending()
  open(path => path.includes('catalog?') ? catalog.response : path.includes('metrics?') ? json([b]) :
    path.endsWith('OZON') ? comments.response : undefined)
  await screen.findByText(b.name)
  // When
  available('Товар',true)
  available('ТО, ₽',true)
  available('Комментарии',false)
  optionsFor('Товар',[b.name])
  optionsFor('ТО, ₽',['10'])
  await catalog.finish(json([a]))
  await comments.finish(Response.json({comments:[]}))
  available('Комментарии',true)
  // Then
  expect(body().textContent).not.toContain(a.name)
  expect(body().textContent).toContain(b.name)
  optionsFor('Комментарии',['(пусто)'])
  expect(field().value).toBe('')
  expect(field().disabled).toBe(false)
})

async function retry(resource: string, delayMetrics = false) {
  const metrics = pending()
  let first = true
  const calls = open(path => {
    if (path.includes(resource) && first) { first = false; return failed() }
    if (delayMetrics && path.includes('metrics?')) return metrics.response
  })
  const button = await screen.findByText('Повторить')
  const before = calls.length
  return {metrics, async repeat() {
    fireEvent.click(button)
    await waitFor(() => expect(screen.queryByRole('alert')).toBeNull())
    expect(calls.slice(before)).toEqual([calls.find(path => path.includes(resource))])
  }}
}

// allureid: 801e5a08-0f1c-420c-8e79-b12a31c5a0ec
it('при ошибке метрик скрывает таблицу и повторяет только метрики', async () => {
  // Given
  const request = await retry('metrics?', true)
  expect(screen.queryByRole('table')).toBeNull()
  // When
  await request.repeat()
  // Then
  available('ТО, ₽',false)
  available('Товар',true)
  available('Комментарии',true)
  expect(field().value).toBe('План')
  expect(body().textContent).toContain(a.name)
  expect(body().querySelector('[data-value-column="4"] .economics-skeleton')).toBeTruthy()
  await request.metrics.finish(json([a]))
  expect(body().textContent).toContain('100')
  expect((screen.getAllByLabelText('Сортировка · ТО, ₽')[0] as HTMLButtonElement).disabled).toBe(false)
})

// allureid: c643f5d5-6177-4ce5-b8db-1c1488c91519
it('каталог можно перезагрузить до готовности метрик', async () => {
  // Given
  const request = await retry('catalog?', true)
  // When
  await request.repeat()
  expect(body().textContent).toContain(a.name)
  await request.metrics.finish(json([a]))
  // Then
  expect(body().rows).toHaveLength(1)
  expect(body().textContent).toContain('100')
})

// allureid: 4e9c7834-5e55-4170-bc21-7503f27c535b
it('при ошибке чтения комментариев скрывает таблицу и сохраняет итоги на повторе', async () => {
  // Given
  const comments = pending(), failure = pending()
  let attempts = 0
  const calls = open(path => path.endsWith('/OZON') ? (++attempts === 1 ? failure.response : comments.response) : undefined)
  await screen.findByRole('button', { name: a.name })
  const summary = totals().textContent
  await failure.finish(failed())
  expect(screen.queryByRole('table')).toBeNull()
  // When
  const before = calls.length
  fireEvent.click(screen.getByRole('button', { name: 'Повторить' }))
  // Then
  expect(calls.slice(before)).toEqual([calls.find(path => path.endsWith('/OZON'))])
  available('Комментарии',false)
  available('ТО, ₽',true)
  available('Товар',true)
  expect(body().querySelector('.ue1c-col-comments .economics-skeleton')).toBeTruthy()
  await comments.finish(Response.json({ comments: [note] }))
  expect(field().value).toBe('План')
  expect(totals().textContent).toBe(summary)
  selectComment('План')
  expect(body().rows).toHaveLength(1)
  expect((screen.getByRole('button', {name:'Фильтр · Комментарии'}) as HTMLButtonElement).disabled).toBe(false)
})

// allureid: a47610c7-4f4e-4946-b6f3-b20227dbef93
it('неуспешная запись оставляет черновик до явного повтора', async () => {
  // Given
  const writes: unknown[] = []
  open((path,init) => {
    if (init?.method !== 'PUT') return path.endsWith('OZON') ? Response.json({comments:[{...note,text:'Старое'}]}) : undefined
    const saved = JSON.parse(String(init.body))
    writes.push(saved)
    return writes.length === 1 ? failed() : Response.json(saved)
  })
  await screen.findByDisplayValue('Старое')
  // When
  fireEvent.change(field(),{target:{value:'Новое'}})
  fireEvent.blur(field())
  const button = await screen.findByText('Повторить')
  expect(field().value).toBe('Новое')
  expect(writes).toHaveLength(1)
  fireEvent.click(button)
  // Then
  await waitFor(() => expect(screen.queryByRole('alert')).toBeNull())
  selectComment('Новое')
  expect(body().rows).toHaveLength(1)
  expect(body().textContent).toContain(a.name)
  expect(writes).toEqual([{...note,text:'Новое'},{...note,text:'Новое'}])
  expect(field().value).toBe('Новое')
})

// allureid: 4f8024d0-d80a-4331-9b63-9c4876e70ba9
it('401 при записи вызывает одну проверку сессии без повтора PUT', async () => {
  // Given
  const calls = open((path,init) => init?.method === 'PUT' || path.endsWith('/session')
    ? Response.json({detail:'auth_required'}, {status:401}) : undefined)
  await screen.findByDisplayValue('План')
  // When
  fireEvent.change(field(),{target:{value:'Тест'}})
  fireEvent.blur(field())
  // Then
  await waitFor(() => expect(useSession.getState().session.status).toBe('anonymous'))
  expect(calls.filter(path => path.startsWith('PUT') || path.endsWith('/session'))).toEqual([
    'PUT /static/checkstock-ui/api/unit-economics-1c/product-comments/OZON','GET /api/auth/session'])
})

// allureid: 24f01aca-53f9-401c-9240-33d75823e87c
it('поздний ответ записи предыдущей сессии не меняет комментарий нового пользователя', async () => {
  // Given
  const late = pending()
  let otherUser = false
  const calls = open((path,init) => {
    if (init?.method === 'PUT') return late.response
    if (otherUser && path.endsWith('/OZON')) return Response.json({comments:[{...note,text:'Б'}]})
  })
  await screen.findByDisplayValue('План')
  fireEvent.change(field(),{target:{value:'А'}})
  fireEvent.blur(field())
  // When
  cleanup()
  otherUser = true
  setUser(43)
  render(<MemoryRouter><OzonEconomics userId={43} /></MemoryRouter>)
  await screen.findByDisplayValue('Б')
  await late.finish(Response.json({...note,text:'А'}))
  // Then
  expect(field().value).toBe('Б')
  expect(calls.filter(path => path.startsWith('PUT'))).toHaveLength(1)
})

// allureid: 4f8669f5-7794-454f-bf99-a163d708b795
it('ДРР, ROI, каналы, теги и неполная поставка различимы по смыслу', async () => {
  // Given
  const margin_coverage = {days:6,expected_days:7,complete:false,missing_dates:['2026-10-01'],partial_dates:[]}
  const partial = {...a, economics_7d:{...a.economics_7d,margin:7,margin_coverage}}
  open(path => path.includes('metrics?') ? json([partial,b,c]) : undefined)
  // When
  await screen.findByText('Стол')
  const row = body().rows[0]
  // Then
  expect(body().querySelectorAll('.ue1c-roi-negative')).toHaveLength(1)
  expect(row.querySelector('.ue1c-roi-negative')?.textContent).toContain('-5%')
  expect(body().querySelector('.ue1c-drr.is-medium')?.textContent).toContain('12%')
  expect(body().querySelector('.ue1c-drr.is-high')?.textContent).toContain('18%')
  expect(row.querySelector('.ue1c-stock-channel.is-fbs')?.textContent).toContain('1')
  expect(row.querySelector('.ue1c-stock-channel.is-fbo')?.textContent).toContain('2')
  expect(row.querySelector('[title*="Север"]')?.textContent).toContain('3')
  expect(row.querySelector('.ue1c-tag-status')?.textContent).toContain('Мало')
  expect(row.querySelector('.ue1c-code-pill')?.textContent).toContain('X7')
  expect(row.querySelector('[title*="2026-10-01"]')?.textContent).toContain('7')
  expect(row.querySelector('.ue1c-drr strong')?.getAttribute('title')).toContain('ТО после отмен')
  expect(row.textContent).toContain('≥ 5')
  expect(totals().textContent).toContain('≥ 15')
})

// allureid: 00ad63c8-8a76-4f5b-9206-173900713f65
it('взвешенный ROI рассчитан по всем страницам магазина и требует полной базы', async () => {
  // Given
  const products = Array.from({length:20},(_,i) => ({...a,id:String(i),article:String(i),
    economics_7d:{turnover:500,margin:1,roi_purchase_value:10,roi:10}}))
  const last = {...a,economics_7d:{turnover:300,margin:60,roi_purchase_value:200,roi:30}}
  const rows = [...products,last,{...b,economics_7d:{margin:999}}]
  open(path => path.includes('metrics?') ? json(rows) : undefined)
  await screen.findByText('Итого · 22')
  // When
  fireEvent.change(screen.getByLabelText('Магазин'),{target:{value:'north'}})
  const actual = () => Array.from(totals().querySelectorAll('[data-column-group=actual]'),el => el.textContent)
  expect(actual().slice(1)).toEqual(['80','20%'])
  fireEvent.click(screen.getByLabelText('Следующая страница'))
  // Then
  expect(body().textContent).toContain('30%')
  expect(actual().slice(1)).toEqual(['80','20%'])
  act(() => updateResource('metrics', () => ({products:[...products,
    {...last,economics_7d:{...last.economics_7d,roi_purchase_value:null}}]})))
  expect(actual().slice(1)).toEqual(['80','—'])
})

// allureid: c76d632c-494d-499b-8e80-1f9e39eeb508
it('поиск и пустые коллекции удаляют старые строки и суммы', async () => {
  // Given
  open(path => path.includes('stock=out_of_stock') ? json([]) : undefined)
  await screen.findByText(a.name)
  const search = screen.getByLabelText('Поиск по всем столбцам таблицы')
  // When
  fireEvent.change(search,{target:{value:'zzz'}})
  expect(screen.getByText(/Ничего не найдено/)).toBeTruthy()
  expect(totals().textContent).toContain('Итого · 0')
  fireEvent.change(search,{target:{value:''}})
  expect(body().rows).toHaveLength(2)
  fireEvent.change(screen.getByLabelText('Фильтр товаров'),{target:{value:'out_of_stock'}})
  await screen.findByText(/Ничего не найдено/)
  // Then
  expect(body().querySelectorAll('.ue1c-product-name')).toHaveLength(0)
  expect(totals().textContent).not.toContain('110')
  expect((screen.getByLabelText('Следующая страница') as HTMLButtonElement).disabled).toBe(true)
  expect((screen.getByLabelText('Предыдущая страница') as HTMLButtonElement).disabled).toBe(true)
  expect(screen.getByText(/Ничего не найдено/)).toBeTruthy()
})

// allureid: cc905b0f-a872-41e7-99ef-34a7203bc8de
it('сегмент отрицательной маржи ждёт метрики, локальные действия не обращаются к API', async () => {
  // Given
  const delayed = pending()
  const calls = open(path => path.includes('metrics?period_days=7&stock=working') ? delayed.response :
    path.includes('metrics?') ? json([a,b,c]) : undefined)
  await screen.findByText('Стол')
  // When
  fireEvent.change(screen.getByLabelText('Фильтр товаров'),{target:{value:'negative'}})
  expect(screen.queryByText(/Ничего не найдено/)).toBeNull()
  await delayed.finish(json([a,b,c]))
  expect(body().rows).toHaveLength(1)
  expect(body().textContent).toContain(a.name)
  choosePeriod('14')
  await screen.findByText(a.name)
  fireEvent.change(screen.getByLabelText('Поиск по всем столбцам таблицы'),{target:{value:'Лампа'}})
  fireEvent.change(screen.getByLabelText('Поиск по всем столбцам таблицы'),{target:{value:''}})
  const products = Array.from({length:21},(_,index) => ({
    ...a,article:String(index),economics_7d:{turnover:index+1,margin:-1},
  }))
  act(() => updateResource('metrics',() => ({products})))
  click('Следующая страница')
  expect(body().rows).toHaveLength(1)
  const menu = menuFor('ТО, ₽')
  fireEvent.change(menu.getByRole('searchbox'),{target:{value:'10'}})
  fireEvent.click(menu.getByText('Отмена'))
  const selection = menuFor('ТО, ₽')
  fireEvent.click(selection.getByText('Сбросить'))
  fireEvent.click(selection.getByLabelText('10'))
  fireEvent.click(selection.getByText('OK'))
  expect(body().querySelector('[data-value-column="4"]')?.textContent).toBe('10')
  const reset = menuFor('ТО, ₽')
  fireEvent.click(reset.getByText(/Выбрать все/))
  fireEvent.click(reset.getByText('OK'))
  expect(body().rows).toHaveLength(20)
  fireEvent.click(menuFor('ТО, ₽').getByText('Сбросить сортировку'))
  click('Колонки')
  click('Увеличить масштаб шапки')
  click('Увеличить масштаб таблицы')
  click('Показатели · Текущая экономика')
  click('Выше · ROI, %')
  fireEvent.click(screen.getByRole('checkbox',{name:'ROI, %'}))
  fireEvent.keyDown(screen.getByLabelText('Изменить ширину · Комментарии'),{key:'ArrowRight'})
  // Then
  expect(calls.map(path => path.replace('GET /static/checkstock-ui/api/','').replace('unit-economics-1c/',''))).toEqual([
    'ui/context','ozon/catalog?stock=in_stock','ozon/metrics?period_days=7&stock=in_stock','product-comments/OZON',
    'ozon/catalog?stock=working','ozon/metrics?period_days=7&stock=working','ozon/metrics?period_days=14&stock=working',
  ])
})

const prefKey = 'checkstock.unit-economics-ozon.columns.'
const click = (label:string) => fireEvent.click(screen.getByLabelText(label))
async function reopen(id:number) {
  cleanup()
  setUser(id)
  render(<MemoryRouter><OzonEconomics userId={id} /></MemoryRouter>)
  await screen.findByText(a.name)
  click('Колонки')
}

// allureid: 7e46e7ad-66b2-4532-8941-29bd18ef5692
it('повреждённые настройки не мешают открыть и настроить таблицу', async () => {
  // Given
  localStorage.setItem(prefKey+42,'{')
  open()
  await screen.findByText(a.name)
  click('Колонки')
  click('Увеличить масштаб шапки')
  // When
  localStorage.setItem(prefKey+42,JSON.stringify({order:['unknown','product','product'],hidden:42,scale:'x',tableScale:999,widths:null}))
  await reopen(42)
  expect(document.querySelectorAll('col[data-column-group=product]')).toHaveLength(1)
  expect(screen.getByLabelText('Масштаб таблицы в процентах')).toHaveProperty('value','100')
  click('Тег')
  await reopen(42)
  // Then
  expect(document.querySelector('col[data-column-group=tag]')).toBeNull()
  expect(document.querySelector('col')?.dataset.columnGroup).toBe('product')
})

// allureid: 013396c0-3355-4573-8291-df48cf351fbf
it('настройки Ozon разделены по пользователям', async () => {
  // Given
  open()
  await screen.findByText(a.name)
  click('Колонки')
  click('Реклама')
  const raise = screen.getByLabelText('Текущая экономика').closest('.ue1c-column-option')!.querySelector('[aria-label="Выше"]')!
  for (let n=0;n<3;n++) {
    fireEvent.click(raise)
    click('Увеличить масштаб шапки')
  }
  // When
  await reopen(43)
  expect(screen.getByLabelText('Реклама')).toHaveProperty('checked',true)
  expect(screen.getByLabelText('Масштаб шапки в процентах')).toHaveProperty('value','100')
  click('Уменьшить масштаб таблицы')
  click('Уменьшить масштаб таблицы')
  fireEvent.click(screen.getByRole('checkbox',{name:'Комментарии'}))
  await reopen(42)
  // Then
  expect(screen.getByRole('checkbox',{name:'Комментарии'})).toHaveProperty('checked',true)
  expect(screen.getByLabelText('Реклама')).toHaveProperty('checked',false)
  expect(screen.getByLabelText('Масштаб шапки в процентах')).toHaveProperty('value','130')
  expect(screen.getByLabelText('Масштаб таблицы в процентах')).toHaveProperty('value','100')
  expect(JSON.parse(localStorage.getItem(prefKey+43)!)).toMatchObject({hidden:['comments'],tableScale:80})
  const order = JSON.parse(localStorage.getItem(prefKey+42)!).order
  expect(order.indexOf('current')).toBeLessThan(order.indexOf('actual'))
})

// allureid: 35d4dc0e-e511-496e-ad91-b79cc4749a0e
it('верхний поиск учитывает идентификаторы, магазин, менеджера, тег, комментарий и числа', async () => {
  // Given
  const target = {...a,article:'ART-X',name:'Лампа',barcode:'987654',mp_sku:876543,manager:'Ирина',tag:'Сезон',economics_7d:{turnover:54321}}
  open(path => path.includes('metrics?') ? json([target,{...c,store_name:'Юг'}]) :
    path.endsWith('OZON') ? Response.json({comments:[{...note,article:target.article,text:'Срочно'}]}) : undefined)
  await screen.findByText('Лампа')
  const input = screen.getByLabelText('Поиск по всем столбцам таблицы')
  for (const value of ['АМП','art-x','98765','87654','сЕв','ИРИ','ЕЗО','роч','5432']) {
    // When
    fireEvent.change(input,{target:{value}})
    // Then
    expect(body().rows).toHaveLength(1)
    expect(body().textContent).toContain('Лампа')
    expect(totals().textContent?.replace(/\s/g,'')).toContain('54321')
  }
  fireEvent.change(input,{target:{value:''}})
  expect(body().rows).toHaveLength(2)
})

function delayedPeriod() {
  const delayed = pending()
  const calls = open(path => path.includes('/metrics?') ? delayed.response : undefined)
  const queries = () => calls.filter(path => path.includes('/metrics?')).map(path => path.split('?')[1])
  async function ready() {
    await delayed.finish(Response.json({ products: [a], period_days: 7, period_mode: 'preset',
      period_from: '2026-12-11', period_to: '2026-12-17', last_complete_day: '2026-12-17' }))
    await screen.findByDisplayValue('17.12.2026')
  }
  return { queries, ready }
}

// allureid: 7174aa50-318d-4178-9cae-a52192258534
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
  expect(queries()).toEqual(['period_days=7&stock=in_stock'])
})

it.each([
  // allureid: fe2d46de-a7bc-4e7d-b83b-962b31ec1d76
  ['', '17.12.2026', 'начал'],
  // allureid: 3f72590c-47ca-40f2-8765-1284228b1db3
  ['09.12.2026', '', 'конец'],
  // allureid: 510192ec-65e2-4e2b-9d3a-55e75a9d45a8
  ['29.02.2025', '01.03.2025', 'дат'],
  // allureid: 7210042d-d3a1-421d-acb1-bf3aadb8bfec
  ['16.12.2026', '15.12.2026', 'позже'],
  // allureid: 9b441cde-b339-4e78-b704-66a169a62b26
  ['31.12.2023', '31.12.2024', '366'],
  // allureid: 888fdf80-d9bc-46e9-ab82-3e86539cdf1d
  ['09.12.2026', '18.12.2026', '17.12.2026'],
  // allureid: 0391d6a3-a621-4f0b-b686-bec2d40de291
  ['01.01.2024', '31.12.2024', ''],
  // allureid: 30ec6db9-7895-46d8-b5a3-7eda4619c61e
  ['17.12.2026', '17.12.2026', ''],
])('проверяет диапазон %s — %s перед отправкой', async (from, to, error) => {
  await checkRange(delayedPeriod(), from, to, error, '&stock=in_stock')
})

const rowFor = (name: string) => within(body()).getByText(name).closest('tr')!
const valueFor = (row: Element, id: number) => row.querySelector<HTMLElement>('[data-measure-id="' + id + '"] strong')!
const values = (row: Element, ...ids: number[]) => ids.map(id => valueFor(row, id).textContent?.replace(/\s/g, ''))
const updates = window.OzonReportUpdates

async function openMargin(articles: string[], from = day, initial = {linked: false, missingCpo: false}) {
  const drawer = storageApi()
  const range = '?date_from=' + from + '&date_to=' + day
  let state = initial
  const products = () => articles.map(article => marginProduct(article, {twoDays: from !== day, ...state}))
  const publication = () => state.linked || (from === prior && !state.missingCpo)
    ? {version: 'v2', published_at: '2027-01-01T11:25:00Z'}
    : {version: 'v1', published_at: '2027-01-01T11:00:00Z'}
  let apply!: Parameters<typeof updates.watch>[2]
  const calls = open((path, init) => {
    if (path.endsWith('/context')) return Response.json({economics_preview: true,
      stores: [{slug: 'S', name: 'Магазин S', marketplaces: ['OZON']}]})
    if (path.includes('/catalog?')) return json(products().map(({article, name, id, store_slug, store_name}) =>
      ({article, name, id, store_slug, store_name})))
    if (path.includes('/metrics?')) return Response.json({products: products().map(tableMetric), period_from: from, period_to: day,
      period_days: from === prior ? 2 : 1, period_mode: 'custom', last_complete_day: '2026-12-31', publication: publication()})
    if (path.includes('/ozon?')) return Response.json({product: {...drawer.product, ...products()[0]}})
    if (path.includes('/history?')) return Response.json({
      today: '2027-01-01', period_from: '2026-12-19', period_to: '2027-01-01',
      days: [{date: day, orders_count: 6, margin_rub: state.linked ? 4487.18 : 4547.12,
        partial_fields: state.linked ? [] : ['ads'], stale_fields: []}],
    })
    if (path.includes('/ozon/')) return drawer.fetch(path, init)
  }, '/sales/unit-economics-1c/ozon' + range)
  vi.stubGlobal('OzonReportUpdates', {...updates, watch: (_url, _shown, refresh) => {
    apply = refresh
    return () => {}
  }} satisfies typeof updates)
  await waitFor(() => expect(apply).toBeTypeOf('function'))
  expect(calls.some(path => path.includes('/metrics' + range + '&stock=in_stock'))).toBe(true)
  fireEvent.change(screen.getByLabelText('Магазин'), {target: {value: 'S'}})
  return async (linked = false) => {
    state = {linked, missingCpo: false}
    await act(() => apply(publication(), new AbortController().signal))
  }
}

// allureid: c18c4394-872e-4ed2-85a7-836884fe39af
it('показывает полную маржу и итог 10 000 при частичных расходах магазина', async () => {
  // Given
  await openMargin(['A', 'B'])
  const search = screen.getByLabelText('Поиск по всем столбцам таблицы')
  // When
  const radio = rowFor('Рация')
  const torch = rowFor('Фонарь')
  // Then
  expect(values(radio, 2, 3, 5, 6, 8)).toEqual(['1515,71', '151,57%', '4547,12', '151,57%', '2952,88*'])
  expect(values(torch, 2, 3, 5, 6)).toEqual(['2726,44', '272,64%', '5452,88', '272,64%'])
  for (const row of [radio, torch]) {
    for (const id of [2, 3, 5, 6]) expect(valueFor(row, id).title).not.toMatch(/неполн|нет данных/i)
  }
  expect(body().rows).toHaveLength(2)
  expect(values(totals(), 5, 6)).toEqual(['10000', '200%'])
  fireEvent.change(search, {target: {value: 'Фонарь'}})
  expect(values(totals(), 5, 6)).toEqual(['5452,88', '272,64%'])
  fireEvent.change(search, {target: {value: ''}})
  expect(values(totals(), 5, 6)).toEqual(['10000', '200%'])
})

// allureid: d12754ca-f2b4-45d9-a092-ac86e754861c
it('снимает пометки у маржи и ROI после появления отчёта CPO за пропущенный день', async () => {
  // Given
  const refresh = await openMargin(['A'], prior, {missingCpo: true, linked: false})
  const row = () => rowFor('Рация')
  expect(values(row(), 5, 6)).toEqual(['4547,12*', '151,57%*'])
  for (const id of [5, 6]) expect(valueFor(row(), id).title).toContain('Нет данных за ' + day)
  // When
  await refresh()
  // Then
  expect(values(row(), 5, 6, 8)).toEqual(['9094,24', '151,57%', '5905,76*'])
  for (const id of [5, 6]) expect(valueFor(row(), id).title).toBe('Учтено 2 из 2 дней.')
})

// allureid: 81abe9ad-21cf-44cf-91d4-9b086e8bdfc8
it('фильтры различают убыток без заказов, отсутствие цены и частичную рекламу', async () => {
  // Given
  await openMargin(['A', 'B', 'C', 'F'])
  const filter = (value: string) => fireEvent.change(screen.getByLabelText('Фильтр товаров'), {target: {value}})
  // When
  filter('negative')
  await screen.findByText('Итого · 1')
  // Then
  expect(values(rowFor('Наушники'), 5)).toEqual(['-40'])
  filter('all')
  await screen.findByText('Итого · 4')
  filter('incomplete')
  await screen.findByText('Итого · 1')
  expect(values(rowFor('Бинокль'), 5)).toEqual(['—'])
  filter('all')
  await screen.findByText('Итого · 4')
  expect(values(rowFor('Рация'), 5)).toEqual(['4547,12'])
  expect(values(rowFor('Фонарь'), 5)).toEqual(['5452,88'])
})

// allureid: e3e97b33-c2d4-47a1-a6ee-7a16923659a2
it('после привязки обновляет прибыль в таблице и истории ровно на 59,94 ₽', async () => {
  // Given
  const dialogs = HTMLDialogElement.prototype
  const original = Object.getOwnPropertyDescriptors(dialogs)
  const key = 'checkstock.unit-economics-ozon.chart.42'
  dialogs.show = function () { this.open = true }
  dialogs.close = function () { this.open = false }
  localStorage.setItem(key, JSON.stringify({series: ['margin'], priceSeriesVersion: 1}))
  const checkCard = async (profit: string) => {
    fireEvent.click(within(body()).getByText('Рация'))
    fireEvent.click(screen.getByRole('tab', {name: 'История'}))
    const point = await screen.findByLabelText(day)
    fireEvent.focus(point)
    expect(screen.getByText('Прибыль · ' + profit + ' ₽')).toBeTruthy()
  }
  const checkTable = () => {
    expect(values(rowFor('Рация'), 5, 8)).toEqual(['4487,18', '3012,82'])
    expect(values(rowFor('Фонарь'), 5)).toEqual(['5452,88'])
    expect(values(totals(), 5)).toEqual(['9940,06'])
  }
  try {
    const refresh = await openMargin(['A', 'B'])
    expect(values(totals(), 5)).toEqual(['10000'])
    await checkCard('4 547,12')
    // When
    await refresh(true)
    // Then
    expect(screen.getByText('Прибыль · 4 487,18 ₽')).toBeTruthy()
    fireEvent.click(screen.getByLabelText('Закрыть'))
    checkTable()
    await checkCard('4 487,18')
    cleanup()
    resetOzon()
    await openMargin(['A', 'B'], day, {linked: true, missingCpo: false})
    checkTable()
  } finally {
    cleanup()
    localStorage.removeItem(key)
    for (const method of ['show', 'close'] as const) {
      if (original[method]) Object.defineProperty(dialogs, method, original[method])
      else Reflect.deleteProperty(dialogs, method)
    }
  }
})
