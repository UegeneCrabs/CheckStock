import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, onTestFinished, test, vi } from 'vitest'
import { ProductDrawer } from '../../src/ozon/ProductDrawer'
import { Operations } from '../../src/ozon/Operations'
import { ozon } from '../../src/ozon/api'
import { resetOzon } from '../../src/ozon/store'
import { requestPath } from '../fixtures/request-path'

const base = ozon + '/prices'
const entry = ozon + '/promotions/entry'
const prefix = '/static/checkstock-ui'
const closed = 'Результат не подтверждён. Блокировка снята. Сверьте цену в Ozon перед новой отправкой'
const busy = /уже выполняется изменение цены|идёт изменение цены/i
const conflict = {detail: 'ozon_price_change_in_progress'}
const time = Date.parse('2026-12-17T10:00:00Z')
const at = (seconds: number) => new Date(time + 1000 * seconds).toISOString()
const plan = {previous_price: 1000, price: 1100, previous_min_price: 800, min_price: 800, currency: 'RUB', old_price: 1600, impacts: []}
const product = {store_slug: 'GOGOL', article: 'A-17'}
const draft = {store: 'GOGOL', article: 'A-17', target_field: 'base_price', target_price: '1100', minimum_only: false, new_min_price: null}
const states = ['checking', 'sending', 'verifying', 'uncertain']
const label = 'Проверить изменение цены'
const confirm = 'Подтвердить отправку в Ozon'
const check = 'Проверить состояние'
const button = (name: string) => screen.getByRole('button', {name}) as HTMLButtonElement
const text = () => document.body.textContent ?? ''
const click = async (name: string) => {
  const target = button(name)
  expect(target.disabled).toBe(false)
  await act(async () => {fireEvent.click(target)})
}
const advance = async (seconds = 0) => {
  await act(async () => {await vi.advanceTimersByTimeAsync(seconds * 1000)})
}

function operation(state: string, extra = {}) {
  const sent = !['prepared', 'checking', 'changed', 'failed'].includes(state)
  return {
    id: 'X', store: 'GOGOL', article: 'A-17', state, plan, updated_at: at(0),
    sent_at: sent ? at(0) : null, verification_deadline_at: sent ? at(900) : null,
    price_sent_at: sent ? at(0) : null, expires_at: at(900), ...extra,
  }
}

function history(items: ReturnType<typeof operation>[], progress = items.some(item => states.includes(item.state))) {
  return {items, price_change_in_progress: progress}
}

function setup(prices: object) {
  const calls: {path: string; body: unknown; method: string; at: number}[] = []
  const api: Record<string, unknown> = {
    prices, preview: operation('prepared', {id: 'Y', expires_at: new Date(Date.now() + 180000).toISOString()}),
    confirm: operation('succeeded', {id: 'Y', updated_at: at(60)}),
  }
  vi.stubGlobal('fetch', async (input: string, options: RequestInit) => {
    const path = requestPath(input)
    calls.push({path, body: options.body && JSON.parse(String(options.body)), method: options.method ?? 'GET', at: Date.now()})
    const action = path.split('?')[0].split('/').pop()!
    const reply = await api[action]
    if (reply instanceof Error) throw reply
    return Response.json(reply, {status: reply && typeof reply === 'object' && 'detail' in reply ? 409 : 200})
  })
  const applied = vi.fn()
  const view = (card = product, price = '1100') => <Operations endpoint={base} product={card} enabled label={label}
    draft={{...draft, article: card.article, store: card.store_slug, target_price: price}} onApplied={applied} />
  const find = (action: string) => calls.filter(call => call.path.split('?')[0].endsWith('/' + action))
  function confirmations(...ids: string[]) {
    expect(find('confirm').map(({path, body, method}) => ({path, body, method}))).toEqual(
      ids.map(id => ({path: prefix + base + '/' + id + '/confirm?store=GOGOL', method: 'POST', body: {confirmed: true}})))
  }
  return {api, calls, view, applied, find, confirmations}
}

beforeEach(() => {
  vi.useFakeTimers({toFake: ['Date', 'setTimeout', 'clearTimeout']})
  vi.setSystemTime(time)
})
afterEach(() => {
  cleanup()
  resetOzon()
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

// allureid: 5ee56c5d-54c3-4620-84ab-9f3df22fd835
test('R01 · Новый расчёт и одно явное подтверждение после закрытия', async () => {
  // Given
  const x = operation('closed_unconfirmed', {plan: {...plan, price: 1050, min_price: 700}})
  const page = setup(history([x]))
  render(page.view())
  await advance()
  expect(text()).toContain(closed)
  await advance(60)
  expect(page.calls).toHaveLength(1)
  const preview = Promise.withResolvers(), accepted = Promise.withResolvers()
  page.api.preview = preview.promise
  page.api.confirm = accepted.promise
  // When
  await click(label)
  expect(screen.queryByText(confirm)).toBeNull()
  expect(page.find('preview')[0].body).toEqual(draft)
  const y = operation('prepared', {id: 'Y', plan: {...plan, previous_price: 1020, min_price: 760}, updated_at: at(60)})
  page.api.prices = history([y, x])
  await act(async () => {preview.resolve(y)})
  expect(text()).toMatch(/1\s*020.*1\s*100.*760/)
  const submit = button(confirm)
  fireEvent.click(submit)
  fireEvent.click(submit)
  page.api.prices = history([operation('verifying', {id: 'Y', updated_at: at(62)}), x])
  await act(async () => {accepted.resolve(operation('checking', {id: 'Y', updated_at: at(61)}))})
  expect(page.applied).not.toHaveBeenCalled()
  page.api.prices = history([operation('succeeded', {id: 'Y', updated_at: at(63)}), x])
  await advance(5)
  // Then
  expect(page.applied).toHaveBeenCalledTimes(1)
  const count = page.calls.length
  await advance(60)
  expect(page.calls).toHaveLength(count)
  page.confirmations('Y')
})

// allureid: 18fdf790-693a-41e4-87e5-fcfec28c650c
test('R02 · При закрытии второго шага известен только результат минимума', async () => {
  // Given
  vi.setSystemTime(at(899))
  const both = {plan: {...plan, min_price: 750}, minimum_verified_at: at(60), price_sent_at: at(120)}
  const page = setup(history([operation('uncertain', both)]))
  render(page.view())
  await advance()
  expect(text()).toMatch(/минимум подтверждён.*750/i)
  // When
  page.api.prices = history([operation('closed_unconfirmed', {...both, updated_at: at(900)})])
  await advance(1)
  // Then
  expect(text()).toContain(closed)
  expect(text()).toMatch(/минимум подтверждён.*750/i)
  const count = page.calls.length
  await advance(180)
  expect(page.calls).toHaveLength(count)
  expect(page.applied).not.toHaveBeenCalled()
  page.confirmations()
})

// allureid: d4039ec5-c811-4355-881b-6d22fa93a047
test('R03 · После partial новый план меняет только цену', async () => {
  // Given
  const x = operation('partial', {issue: 'interrupted', plan: {...plan, min_price: 750}, minimum_verified_at: at(10), price_sent_at: null})
  const page = setup(history([x]))
  const y = operation('prepared', {id: 'Y', plan: {...plan, previous_min_price: 750, min_price: 750}})
  page.api.preview = y
  render(page.view())
  await advance()
  expect(text()).toMatch(/минимум (изменён|подтверждён).*750/i)
  await advance(60)
  expect(page.calls).toHaveLength(1)
  // When
  page.api.prices = history([y, x])
  await click(label)
  expect(page.find('preview')[0].body).toEqual(draft)
  page.confirmations()
  page.api.prices = history([{...y, state: 'succeeded', updated_at: at(61)}, x])
  await click(confirm)
  // Then
  page.confirmations('Y')
  expect(page.applied).toHaveBeenCalledTimes(1)
  expect(text()).toMatch(/минимум изменён/i)
  expect(page.find('check')).toHaveLength(0)
})

// allureid: 4c7ed5e3-2167-43a0-b558-6773561ee8dd
test('R05 · Чужой резерв при пустом журнале допускает запрос нового плана', async () => {
  // Given
  vi.setSystemTime(at(899))
  const page = setup(history([], true))
  const y = page.api.preview
  page.api.preview = conflict
  render(page.view())
  await advance()
  expect(text()).toMatch(busy)
  // When
  await click(label)
  expect(page.calls.at(-1)?.path).toBe(prefix + base + '?store=GOGOL&article=A-17')
  expect(text()).toMatch(busy)
  await advance(1)
  page.api.preview = y
  page.api.prices = history([])
  await click(label)
  await advance(60)
  // Then
  expect(button(confirm).disabled).toBe(false)
  expect(text()).not.toMatch(busy)
  expect(page.find('preview')).toHaveLength(2)
  expect(page.find('check')).toHaveLength(0)
  page.confirmations()
})

// allureid: 5bc79b2f-9aa6-4698-a641-880e77120459
test('R06 · Конфликт при предпросмотре обновляет историю', async () => {
  // Given
  const x = operation('rejected')
  const page = setup(history([x]))
  const response = Promise.withResolvers()
  page.api.preview = response.promise
  const view = render(page.view())
  await advance()
  expect(text()).not.toMatch(busy)
  view.unmount()
  await advance()
  const delayed = Promise.withResolvers()
  page.api.prices = delayed.promise
  render(page.view())
  await advance()
  // When
  await click(label)
  expect(button(label).disabled).toBe(true)
  expect(screen.queryByText(confirm)).toBeNull()
  page.api.prices = history([x], true)
  await act(async () => {response.resolve(conflict)})
  // Then
  expect(screen.getByRole('alert').textContent).toMatch(busy)
  await act(async () => {delayed.resolve(history([x]))})
  expect(page.find('prices')).toHaveLength(3)
  expect(screen.queryByText(confirm)).toBeNull()
  expect(page.calls.at(-1)?.path).toBe(prefix + base + '?store=GOGOL&article=A-17')
  expect(document.querySelectorAll('li')).toHaveLength(1)
  expect(page.find('preview')).toHaveLength(1)
  page.confirmations()
})

// allureid: 6508ddeb-ffa7-43a8-b39e-03674e71a48f
test('R07 · Старый settings_conflict при confirm не повторяет отправку', async () => {
  // Given
  const page = setup({items: []})
  const x = operation('prepared', {verification_deadline_at: undefined})
  page.api.preview = x
  page.api.confirm = {detail: 'settings_conflict'}
  render(page.view())
  await advance()
  // When
  page.api.prices = {items: [x]}
  await click(label)
  await click(confirm)
  await advance(960)
  // Then
  expect(text()).toMatch(busy)
  expect(page.calls.at(-1)?.path).toBe(prefix + base + '?store=GOGOL&article=A-17')
  expect(page.find('preview')).toHaveLength(1)
  page.confirmations('X')
})

// allureid: 704019f7-5803-4f0b-9e88-70de9e88bfae
test('R08 · Нет остатка и нет сообщения об активной отправке', async () => {
  // Given
  const page = setup(history([operation('rejected')]))
  page.api.preview = {detail: 'ozon_product_no_stock'}
  render(page.view())
  await advance()
  // When
  await click(label)
  await advance(960)
  // Then
  expect(text()).toContain('приостановлена до появления остатка')
  expect(text()).not.toMatch(busy)
  expect(page.calls.at(-1)?.path).toBe(prefix + base + '?store=GOGOL&article=A-17')
  expect(page.find('preview')).toHaveLength(1)
  expect(page.find('check')).toHaveLength(0)
  page.confirmations()
})

function tab(state: string, start: number) {
  vi.setSystemTime(at(start))
  const article = 'A-' + (17 + states.indexOf(state))
  const x = operation(state, {article, expires_at: at(Math.min(start + 179, 900))})
  const page = setup(history([x]))
  render(page.view({...product, article}))
  return page
}

// allureid: f56b36b8-2cf2-4afb-a41c-3547fbc78c17
test('R09 · Четыре стадии завершают опрос после однократной сверки на границе', async () => {
  for (const state of states) {
    // Given
    const page = tab(state, 870)
    await advance()
    for (let i = 0; i < 11; i++) await advance(2.5)
    await advance(1.5)
    // When
    vi.setSystemTime(at(901))
    document.dispatchEvent(new Event('visibilitychange'))
    vi.setSystemTime(at(899))
    await advance(1)
    expect(page.calls.at(-1)?.at, state).toBe(time + 900000)
    await advance(1800)
    const count = page.calls.length
    await advance(900)
    // Then
    expect(page.calls, state).toHaveLength(count)
    expect(text()).not.toContain('Блокировка снята')
    expect(page.find('preview')).toHaveLength(0)
    if (state === 'uncertain') {
      page.api.check = operation(state, {article: 'A-20'})
      await click(check)
      expect(page.find('check').at(-1)?.path).toBe(prefix + base + '/X/check?store=GOGOL')
      page.api.preview = conflict
      await click(label)
      expect(text()).toMatch(busy)
    }
    page.confirmations()
    cleanup()
    resetOzon()
  }
})

// allureid: 1fa341f8-4676-497e-b2e4-39dd36dfd55a
test('R10 · Ошибки останавливают опрос, ручное обновление доступно', async () => {
  for (const state of states) {
    // Given
    const page = tab(state, 60)
    await advance()
    page.api.prices = new Error('offline')
    // When
    for (let i = 0; i < 4; i++) await advance(10)
    const count = page.calls.length
    await advance(30)
    // Then
    expect(count).toBe(2)
    expect(page.calls).toHaveLength(count)
    expect(text()).not.toMatch(/Блокировка снята|Выполнено/)
    if (state === 'uncertain') {
      await advance(770)
      expect(page.calls).toHaveLength(count + 1)
      await advance(60)
      expect(page.calls).toHaveLength(count + 1)
    }
    if (state === 'verifying') {
      expect(screen.getByRole('alert')).toBeTruthy()
      page.api.prices = history([operation('closed_unconfirmed', {article: 'A-19', updated_at: at(900)})])
      await click('Повторить')
      expect(text()).toContain(closed)
      const done = page.calls.length
      await advance(1200)
      expect(page.calls).toHaveLength(done)
    }
    expect(page.find('preview')).toHaveLength(0)
    page.confirmations()
    cleanup()
    resetOzon()
  }
})

// allureid: 61a61a27-791c-4cae-b78b-59b33e6f4c1d
test('R11 · Запоздалый результат прежней карточки не меняет другой магазин', async () => {
  // Given
  const page = setup(history([operation('verifying')]))
  const view = render(page.view())
  await advance()
  const delayed = Promise.withResolvers()
  page.api.prices = delayed.promise
  await advance(3)
  expect(page.find('prices')).toHaveLength(2)
  // When
  page.api.prices = history([])
  view.rerender(page.view({...product, store_slug: 'TRIS'}, '1650'))
  await advance()
  const result = history([operation('succeeded', {updated_at: at(12)})])
  await act(async () => {delayed.resolve(result)})
  expect(page.applied).not.toHaveBeenCalled()
  expect(text()).not.toMatch(/1\s*100|Выполнено/)
  page.api.preview = operation('prepared', {id: 'Y', store: 'TRIS', plan: {...plan, previous_price: 1600, price: 1650}})
  await click(label)
  // Then
  expect(page.find('preview')[0].body).toMatchObject({store: 'TRIS', article: 'A-17', target_price: '1650'})
  expect(text()).toMatch(/1\s*600.*1\s*650/)
  page.api.prices = result
  view.rerender(page.view())
  await advance()
  expect(text()).not.toMatch(/1\s*650/)
  expect(text()).toMatch(/Выполнено|подтверждена/i)
  expect(page.calls.at(-1)?.path).toBe(prefix + base + '?store=GOGOL&article=A-17')
  expect(page.find('check')).toHaveLength(0)
  page.confirmations()
})

// allureid: e1fd3739-917c-48c8-a769-eaed3426d781
test('R12 · Возврат без сброса кеша и семь освобождённых операций', async () => {
  // Given
  const page = setup(history([operation('uncertain')]))
  const view = render(page.view())
  await advance()
  fireEvent.click(document.querySelector('summary')!)
  fireEvent.click(document.querySelector('li button')!)
  view.unmount()
  await advance()
  const old = Array.from({length: 7}, (_, index) => operation('uncertain', {
    id: 'old-' + index, sent_at: at(-1800), price_sent_at: at(-1800), verification_deadline_at: at(-900),
  }))
  page.api.prices = history([operation('closed_unconfirmed'), ...old], false)
  page.api.preview = operation('prepared', {id: 'Y', plan: {...plan, price: 1120}})
  // When
  render(page.view(product, '1120'))
  await advance()
  expect(page.find('prices')).toHaveLength(2)
  expect(text()).toContain(closed)
  fireEvent.click(document.querySelector('summary')!)
  fireEvent.click(document.querySelectorAll('li button')[1])
  await click(label)
  // Then
  expect(text()).toMatch(/1\s*120/)
  const count = page.calls.length
  await advance(1200)
  expect(page.calls).toHaveLength(count)
  page.confirmations()
})

const card = {...product, id: 'gogol-17', name: 'Товар', store_name: 'GOGOL', barcode: null,
  image_url: null, mp_sku: null, mp_product_id: null, stock_paused: false}

function setupDrawer() {
  vi.stubGlobal('matchMedia', () => ({matches: false, addEventListener: vi.fn(), removeEventListener: vi.fn()}))
  vi.stubGlobal('OzonHistoryBars', {defaultHeight: 200, layout: () => ({axis: null})})
  const original = Object.getOwnPropertyDescriptors(HTMLDialogElement.prototype)
  onTestFinished(() => {
    for (const key of ['show', 'showModal', 'close'] as const) {
      if (original[key]) Object.defineProperty(HTMLDialogElement.prototype, key, original[key])
      else Reflect.deleteProperty(HTMLDialogElement.prototype, key)
    }
  })
  HTMLDialogElement.prototype.show = HTMLDialogElement.prototype.showModal = function () {this.open = true}
  HTMLDialogElement.prototype.close = function () {this.open = false}
}

async function openDrawer() {
  render(<ProductDrawer product={card} userId={11} period="" onClose={vi.fn()} openProduct={vi.fn()} />)
  await advance()
}

// allureid: bb062da5-b10a-48c5-9a80-c1c88ada3a5d
test('R13 · Проверка и вступление в акцию независимы от занятости цены', async () => {
  // Given
  const page = setup(history([], true))
  const promo = {store: 'GOGOL', article: 'A-17', action_id: 42, price: '900', currency: 'RUB', stock: 2}
  const e = {id: 'E', state: 'prepared', updated_at: at(0), price: {amount: '900', currency: 'RUB'}}
  const success = {...e, state: 'succeeded', updated_at: at(2)}
  Object.assign(page.api, {
    ozon: {product: {...card, price: {base_price: {}, seller_price: {}, black_price: {}, green_price: {}},
      details: {}, commission: {}, logistics: {snapshot: null}, storage: {snapshot: null}}},
    'target-price': {rows: []}, history: {days: []}, entry: {items: []},
    promotions: {complete: true, checked_at: at(0), items: [{
      status: 'candidate', action: {id: 42, title: 'Зима', date_start: null, date_end: null},
      product: {stock: 12, min_stock: 2, max_action_price: {amount: '950', currency: 'RUB'}},
    }]},
    preview: e, confirm: {...e, state: 'checking', updated_at: at(1)}, check: success,
  })
  setupDrawer()
  await openDrawer()
  fireEvent.click(screen.getByText('Журнал изменения цен'))
  await advance()
  // When
  fireEvent.click(screen.getByRole('tab', {name: 'Акции'}))
  await advance()
  await click('Зима')
  fireEvent.change(screen.getByLabelText('Цена акции'), {target: {value: '900'}})
  fireEvent.change(screen.getByLabelText('Количество'), {target: {value: '2'}})
  await click('Проверить вступление в акцию')
  await click(confirm)
  page.api.entry = {items: [success]}
  await click(check)
  // Then
  expect(page.find('preview')).toMatchObject([{path: prefix + entry + '/preview', body: promo}])
  expect(page.find('confirm')).toMatchObject([{path: prefix + entry + '/E/confirm?store=GOGOL', body: {confirmed: true}}])
  expect(page.find('check')).toMatchObject([{path: prefix + entry + '/E/check?store=GOGOL'}])
  expect(page.find('promotions')).toHaveLength(2)
  expect(page.find('prices')).toHaveLength(1)
  expect(text()).toContain('Выполнено')
  expect(text()).toMatch(busy)
  expect(text()).not.toContain(closed)
})

// allureid: 569e311e-07cf-40e4-b265-4e10a5f67d04
test('R14 · Отказ по устаревшему плану требует отдельного подтверждения нового', async () => {
  // Given
  vi.setSystemTime(at(840))
  const page = setup(history([]))
  page.api.preview = operation('prepared', {expires_at: at(1020)})
  page.api.confirm = operation('changed', {issue: 'changed', updated_at: at(910)})
  render(page.view())
  await advance()
  // When
  await click(label)
  await advance(70)
  page.confirmations()
  await click(confirm)
  expect(text()).toMatch(/повторите предпросмотр/i)
  expect(screen.queryByText(confirm)).toBeNull()
  page.api.preview = operation('prepared', {id: 'Y', expires_at: at(1090)})
  page.api.confirm = operation('succeeded', {id: 'Y', updated_at: at(920)})
  await click(label)
  page.confirmations('X')
  await click(confirm)
  // Then
  page.confirmations('X', 'Y')
  expect(page.applied).toHaveBeenCalledTimes(1)
})

const skipped = /участие в акциях не проверялось/i
const direct = {target_field: 'base_price', target_price: '1100',
  plan: {...plan, min_price: 500, previous_min_price: 500, promotions_skipped: true,
    prediction: {base_price: 1100, seller_price: 990, black_price: null, green_price: null}}}
const incomplete = {issue: 'incomplete', plan: null, sent_at: null, price_sent_at: null, verification_deadline_at: null}

function detail(basePrice = 1000, seller = 900) {
  return {product: {...card, price: {base_price: {amount: basePrice}, seller_price: {amount: seller},
    black_price: {amount: 810}, green_price: {amount: 729}},
    details: {}, commission: {}, logistics: {snapshot: null}, storage: {snapshot: null}}}
}

async function priceCard(items: ReturnType<typeof operation>[] = [], minimum = 500) {
  const page = setup(history(items))
  Object.assign(page.api, {
    ozon: detail(), 'target-price': {rows: []}, history: {days: []}, promotions: new Error('offline'),
    limits: {price: 1000, min_price: minimum, currency: 'RUB'},
  })
  setupDrawer()
  await openDrawer()
  page.calls.length = 0
  return page
}

function expectPrices(basePrice = '1000', seller = '900') {
  const prices = [/Цена поставщика/, /Цена с учётом акции/, /Цена с СПП/, /Цена с Кошельком/]
  expect(prices.map(name => (screen.getByRole('textbox', {name}) as HTMLInputElement).value))
    .toEqual([basePrice, seller, '810', '729'])
}

async function expand(title: string) {
  fireEvent.click(screen.getByText(title))
  await advance()
}

async function selectHistory(state: RegExp) {
  await expand('Журнал изменения цен')
  await expand('История операций')
  fireEvent.click(screen.getByRole('button', {name: state}))
  await advance()
}

async function preview(field: string, value: string) {
  await click('Сохранить цену')
  fireEvent.change(screen.getByLabelText('Цена Ozon'), {target: {value: field}})
  fireEvent.change(screen.getByLabelText('Новое значение'), {target: {value}})
  await click(label)
}

function expectPreview(page: ReturnType<typeof setup>, values = {}) {
  expect(page.find('preview')).toMatchObject([{path: prefix + base + '/preview', method: 'POST', body: {...draft, ...values}}])
  expect(page.calls.filter(({path}) => path.includes('/promotions'))).toEqual([])
}

function expectBlocked() {
  expect(text()).toMatch(/Операция недоступна.*неполные данные/)
  expect(text()).not.toMatch(skipped)
  expect(screen.queryByText(confirm)).toBeNull()
}

// allureid: ced77547-1e25-495f-9c57-b2e4652646ac
test('RE01 · Прямая цена подтверждается один раз без проверки акций и потери витрины', async () => {
  // Given
  const page = await priceCard()
  const pending = Promise.withResolvers(), accepted = Promise.withResolvers()
  page.api.preview = pending.promise
  page.api.confirm = accepted.promise
  // When
  await preview('base_price', '1100')
  expect(screen.queryByText(confirm)).toBeNull()
  page.confirmations()
  const x = operation('prepared', direct)
  page.api.prices = history([x])
  await act(async () => {pending.resolve(x)})
  expect.soft(text()).toMatch(skipped)
  expect(text()).not.toMatch(/участие ожидается|акций нет/i)
  const submit = button(confirm)
  fireEvent.click(submit)
  fireEvent.click(submit)
  const checking = operation('checking', {...direct, updated_at: at(1)})
  page.api.prices = history([checking])
  await act(async () => {accepted.resolve(checking)})
  expect(text()).toContain('Проверяем')
  expect(text()).not.toContain('Выполнено')
  const refreshed = {base_price: {amount: 1100}, seller_price: {amount: 987}}
  page.api.ozon = detail(1100, 987)
  page.api.prices = history([operation('succeeded', {...direct, updated_at: at(2), refreshed})])
  await advance(3)
  // Then
  expect(text()).toContain('Выполнено')
  await click('Закрыть изменение цены')
  expectPrices('1100', '987')
  await selectHistory(/Выполнено/)
  expectPreview(page)
  page.confirmations('X')
  expect(text()).toMatch(skipped)
})

test.each([
  // allureid: 4b5dfbc7-f32a-4130-8f3d-ba50594b1454
  ['RE02 · Цена с акцией', 'seller_price', '990'],
  // allureid: e5a1c26c-c01c-4d70-afa2-5d672995068e
  ['RE03 · Цена с СПП', 'black_price', '891'],
  // allureid: 87d5c291-14c4-48e9-baf9-e36acd768004
  ['RE04 · Цена с Кошельком', 'green_price', '801,90'],
])('%s блокируется при неполной проверке акций', async (_, field, value) => {
  // Given
  const page = await priceCard()
  const target = {target_field: field, target_price: value.replace(',', '.')}
  const x = operation('blocked', {...incomplete, ...target})
  page.api.preview = x
  // When
  await preview(field, value)
  expectBlocked()
  page.api.prices = history([x])
  await click('Закрыть изменение цены')
  await selectHistory(/Операция недоступна/)
  // Then
  expectPreview(page, target)
  expectBlocked()
  expectPrices()
  page.confirmations()
})

// allureid: cf75f3b8-2d32-4a2a-bba0-5274ba365697
test('RE05 · Только минимум требует полной проверки акций', async () => {
  // Given
  const page = await priceCard([], 800)
  page.api.preview = operation('blocked', {...incomplete, target_field: 'base_price', target_price: '1000'})
  // When
  await expand('Минимальная цена Ozon')
  fireEvent.change(screen.getByLabelText('Новый минимум, ₽'), {target: {value: '750'}})
  await preview('base_price', '')
  // Then
  expectBlocked()
  cleanup()
  await openDrawer()
  await expand('Минимальная цена Ozon')
  expect(text()).toMatch(/Минимум Ozon · 800 RUB/)
  expectPrices()
  expectPreview(page, {target_price: '1000', minimum_only: true, new_min_price: '750'})
  page.confirmations()
})

test.each([
  // allureid: bf894ec9-f0de-4a6f-8cf6-fb7e50827559
  ['RE06 · Минимум применён, цена отклонена', 'partial', 'Цена отклонена из-за карантина'],
  // allureid: 82dbfd6b-cf4f-4904-9e3c-63a382f4892d
  ['RE09 · Отказ в прямой цене', 'rejected', 'Изменение заблокировано площадкой'],
])('%s с причиной в журнале', async (_, state, message) => {
  // Given
  const partial = state === 'partial'
  const page = await priceCard([], partial ? 800 : 500)
  const target = partial ? {...direct, plan: {...direct.plan, previous_min_price: 800, min_price: 750}} : direct
  page.api.preview = operation('prepared', target)
  page.api.confirm = operation('checking', {...target, updated_at: at(1)})
  if (partial) {
    await expand('Минимальная цена Ozon')
    fireEvent.change(screen.getByLabelText('Новый минимум, ₽'), {target: {value: '750'}})
  }
  // When
  await preview('base_price', '1100')
  expect.soft(text()).toMatch(skipped)
  expect(text()).toMatch(/1\s*000.*1\s*100/)
  if (partial) expect(text()).toMatch(/800.*750/)
  if (partial) page.api.limits = {price: 1000, min_price: 750, currency: 'RUB'}
  page.api.prices = history([operation(state, {...target, issue: 'rejected', errors: [{code: 'REJECTED', message}],
    minimum_verified_at: partial ? at(2) : null, price_sent_at: at(3), updated_at: at(4)})])
  await click(confirm)
  await click('Закрыть изменение цены')
  // Then
  const status = partial ? /Минимум изменён/ : /Ozon отклонил/
  await selectHistory(status)
  expect.soft(text()).toContain(message)
  if (partial) {
    expect(text()).toMatch(/Минимум подтверждён.*750/)
    expect(text()).toContain('Минимум Ozon · 750 RUB')
  } else {
    cleanup()
    await openDrawer()
    await selectHistory(status)
  }
  await advance(6)
  expectPreview(page, {new_min_price: partial ? '750' : null})
  page.confirmations('X')
  expectPrices()
  expect(text()).not.toContain('Выполнено')
  expect(text()).toMatch(/1\s*100/)
  expect.soft(text()).toMatch(skipped)
  expect(text()).toContain(message)
})

// allureid: e1618534-d95a-44c4-a83b-fdaf020969c0
test('RE08 · Старая запись сохраняет оценку участия и неизвестные суммы', async () => {
  // Given
  const legacy = {...plan, impacts: [{action_id: 31, title: 'Зимняя распродажа', expected_participation: true}],
    prediction: {base_price: 1100, seller_price: 990, black_price: 891, green_price: 801.90}}
  const page = await priceCard([operation('succeeded', {...direct, plan: legacy})])
  // When
  await selectHistory(/Выполнено/)
  // Then
  expect(text()).toMatch(/1\s*000.*1\s*100/)
  expect(text()).toMatch(/Зимняя распродажа.*Участие ожидается/)
  expect(text()).not.toMatch(skipped)
  for (const [label, expected] of [['Цена с СПП', '891 ₽'], ['Цена с Кошельком', '801,9 ₽']]) {
    const row = screen.getByRole('row', {name: new RegExp('^' + label)})
    expect(within(row).getAllByRole('cell').map(cell => cell.textContent)).toEqual(['—', expected])
  }
  expect(page.calls.some(call => call.method === 'POST')).toBe(false)
})

test.each([
  // allureid: 541c1683-d4fe-4650-8539-36f7a6b98f3e
  ['RE07 · Цена с акцией', 'seller_price', '990,25', 'blocked'],
  // allureid: 38a67576-259b-4fb2-bbe2-36122e2ae4fb
  ['RE10 · Цена с СПП', 'black_price', '891', 'prepared'],
  // allureid: 42e9d4e6-49f4-407f-8950-eb13970c0f1c
  ['RE11 · Цена с Кошельком', 'green_price', '801,90', 'prepared'],
])('%s повторно проверяется без уже изменённого минимума', async (_, field, value, state) => {
  // Given
  const target = {target_field: field, target_price: value.replace(',', '.')}
  const x = operation('partial', {...target, issue: 'interrupted', plan: {...plan, min_price: 750},
    minimum_verified_at: at(1), price_sent_at: null})
  const page = await priceCard([x], 750)
  const y = {id: 'Y', ...target, plan: {...plan, min_price: 750, previous_min_price: 750, promotions_skipped: false}}
  page.api.preview = operation(state, {...y, ...(state === 'blocked' ? incomplete : {})})
  // When
  await selectHistory(/Минимум изменён/)
  expect(text()).toMatch(/Минимум подтверждён.*750/)
  page.confirmations()
  await expand('Журнал изменения цен')
  await preview(field, value)
  // Then
  expectPreview(page, target)
  page.confirmations()
  if (state === 'blocked') {
    expectBlocked()
  } else {
    expect(text()).not.toMatch(skipped)
    expect(text()).toMatch(/750.*750/)
    page.api.confirm = operation('checking', {...y, updated_at: at(2)})
    page.api.prices = history([operation('succeeded', {...y, updated_at: at(3)}), x])
    await click(confirm)
    page.confirmations('Y')
    expect(text()).toContain('Выполнено')
    await expand('История операций')
    expect(screen.getByRole('button', {name: /Минимум изменён/})).toBeTruthy()
  }
})
