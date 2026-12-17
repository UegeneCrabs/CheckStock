import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { ProductDrawer } from '../../src/ozon/ProductDrawer'
import { Operations } from '../../src/ozon/Operations'
import { ozon } from '../../src/ozon/api'
import { resetOzon } from '../../src/ozon/store'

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
  vi.stubGlobal('fetch', async (path: string, options: RequestInit) => {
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

// allureid: bb062da5-b10a-48c5-9a80-c1c88ada3a5d
test('R13 · Проверка и вступление в акцию независимы от занятости цены', async ({onTestFinished}) => {
  // Given
  const page = setup(history([], true))
  const card = {...product, id: 'gogol-17', name: 'Товар', store_name: 'GOGOL', barcode: null,
    image_url: null, mp_sku: null, mp_product_id: null, stock_paused: false}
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
  vi.stubGlobal('matchMedia', () => ({matches: false, addEventListener: vi.fn(), removeEventListener: vi.fn()}))
  vi.stubGlobal('OzonHistoryBars', {defaultHeight: 200, layout: () => ({axis: null})})
  const original = Object.getOwnPropertyDescriptors(HTMLDialogElement.prototype)
  onTestFinished(() => {
    for (const key of ['showModal', 'close'] as const) {
      if (original[key]) Object.defineProperty(HTMLDialogElement.prototype, key, original[key])
      else Reflect.deleteProperty(HTMLDialogElement.prototype, key)
    }
  })
  HTMLDialogElement.prototype.showModal = function () {this.open = true}
  HTMLDialogElement.prototype.close = function () {this.open = false}
  render(<ProductDrawer product={card} userId={11} period="" onClose={vi.fn()} openProduct={vi.fn()} />)
  await advance()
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
