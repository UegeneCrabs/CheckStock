import { cleanup, fireEvent, screen, within } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import type { Detail } from '../../src/yandex-economics/api'
import { a, aName, calculated, calculationPath, detail, network, open, openCard } from '../fixtures/yandex-economics'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.unstubAllEnvs()
})

const prices = { seller_price: 1000, buyer_price: 870, pay_price: 820, seller_fresh: true }
const base = { ...prices, purchase_price: 500, fulfillment_cost: 35, plan_drr: 7, buyout_percent: 91, advertising_per_buyout: 42 }
const drawer = () => within(screen.getByRole('complementary', { name: aName }))
const toggle = () => fireEvent.click(drawer().getByRole('switch'))
const field = (name: string) => drawer().getByRole('textbox', { name })
const result = (name: string) => {
  const summary = within(drawer().getByRole('complementary'))
  return summary.getByText(name).parentElement!.querySelector('strong')!
}

async function show(config?: Detail) {
  network(url => url.pathname === calculationPath && url.searchParams.has('article')
    ? calculated(config ? [{ ...a, price_check: prices, ym_economics: config }] : [], url.searchParams) : undefined)
  open()
  await openCard()
  await drawer().findByText(config ? 'Расчёт чистой прибыли' : 'Товар не найден.')
}

// allureid: 33a4012e-0031-4c5b-9682-8b5b4747bbbf
it('показывает один компактный расчёт перед историей', async () => {
  // Given
  await show({ ...detail(777), scheme: 'FBS', calculator_values: base, result: { margin: 999 },
    calculator_result: { margin: 113, roi: 22.6 } })
  expect(drawer().getByRole('switch')).toHaveProperty('checked', false)
  // When
  toggle()
  toggle()
  // Then
  const card = drawer()
  expect(card.getAllByRole('tab').map(tab => tab.textContent)).toEqual(['Экономика', 'Параметры 1С'])
  expect(card.getByText('Расчёт чистой прибыли').compareDocumentPosition(card.getByText('История по дням')))
    .toBe(Node.DOCUMENT_POSITION_FOLLOWING)
  expect(card.getByText(/Модель работы · FBS/)).toBeTruthy()
  for (const [label, value] of Object.entries({
    'Цена без СПП': '1 000', 'Цена с СПП': '870', 'Цена с картой Пэй': '820',
    'Текущий минимум': '—', 'Новый минимум': '—', 'Закупочная стоимость': '500',
    'Затраты на ФФ': '35', 'ДРР с выкупом': '7', 'Процент выкупа': '91', 'Реклама на один выкуп': '42',
  })) expect(field(label)).toHaveProperty('value', value)
  expect(result('Чистая прибыль на штуку').textContent).toBe('113,00 ₽')
  expect(result('ROI').textContent).toBe('22,6%')
  expect(result('Маржинальность').textContent).toBe('—')
  expect(result('Целевая цена').textContent).toBe('—')
  expect(card.queryByRole('heading', { name: 'Логистика' })).toBeNull()
})

// allureid: f80c525f-2cd2-4639-b75f-a9d3a76bcd04
it('сопоставляет ставки с суммами и сохраняет базовые поля', async () => {
  // Given
  await show({ calculator_values: { ...base, commission_percent: 12, company_commission_percent: 3,
    payment_acceptance: 5, acquiring_percent: 2, vat_percent: 20, usn_percent: 6, loss_percent: 1, disposal_cost: 9 },
    calculator_result: { margin: 13, costs: { commission: 120, company_commission: 30, acquiring: 20, vat: 150, usn: 60 } } })
  // When
  toggle()
  toggle()
  toggle()
  // Then
  for (const [label, rate, cost] of [
    ['Комиссия ЯМ', '12', '120'], ['Комиссия компании', '3', '30'],
    ['Перевод платежа (Эквайринг 1)', '2', '20'], ['НДС', '20', '150'], ['УСН', '6', '60'],
  ]) {
    expect(field(label)).toHaveProperty('value', rate)
    expect(field(label + ', сумма')).toHaveProperty('value', cost)
  }
  for (const [label, value] of Object.entries({ 'Приём платежа (Эквайринг 2)': '5', Хранение: '—',
    Потери: '1', Утилизация: '9', 'Цена с СПП': '870', 'Скидка СПП': '—', 'Скидка Пэй': '—' }))
    expect(field(label)).toHaveProperty('value', value)
  const ads = within(drawer().getByRole('table', { name: 'Реклама за выбранный период' }))
  for (const label of ['ДРР', 'На единицу', 'Всего', 'Пояснение'])
    expect(ads.getByRole('columnheader', { name: label })).toBeTruthy()
  for (const name of ['Буст продаж', 'Буст показов']) {
    const channel = within(ads.getByRole('row', { name: new RegExp(name) }))
    expect(channel.getAllByRole('cell')).toHaveLength(4)
  }
  expect(result('Чистая прибыль на штуку').textContent).toBe('13,00 ₽')
})

// allureid: 5de1651f-6e22-4c86-924b-a977ab9eba3b
it('сразу раскрывает логистику и отключённый выбор категории ЯМ', async () => {
  // Given
  await show({ calculator_values: { logistics_total: 146, delivery_customer: 50, middle_mile: 60,
    delivery_other: 10, transit_cost: 20, logistics_returns: 6, volume_l: 2.5 } })
  // When
  toggle()
  // Then
  for (const label of ['Поиск категории', 'Выбор категории']) expect(drawer().getByLabelText(label)).toHaveProperty('disabled', true)
  for (const [label, value] of Object.entries({ 'Логистика на один выкуп': '146', 'Доставка покупателю': '50',
    'Средняя миля': '60', 'Прочая доставка': '10', Транзит: '20', Возвраты: '6', Объём: '2,5',
    Маршрут: '—', Оценка: '—', 'Пояснение к логистике': '—' })) expect(field(label)).toHaveProperty('value', value)
  expect(drawer().queryByText(/Кошелёк|FBO|Ozon/i)).toBeNull()
})

// allureid: 0d66ac98-7037-4b87-9b35-b23aaa797775
it('сохраняет нулевые расходы, убыток и сообщения резервного расчёта', async () => {
  // Given
  const messages = ['Нет данных по ФФ', 'Расчёт неполный']
  await show({ scheme: 'FBY', values: { purchase_price: 0, fulfillment_cost: null, logistics_total: 0 },
    result: { margin: -125, roi: -25, messages } })
  // When
  for (const detailed of [false, true]) {
    if (detailed) toggle()
    // Then
    expect(drawer().getByText(/Модель работы · FBY/)).toBeTruthy()
    expect(field('Закупочная стоимость')).toHaveProperty('value', '0')
    expect(field('Затраты на ФФ')).toHaveProperty('value', '—')
    if (detailed) expect(field('Логистика на один выкуп')).toHaveProperty('value', '0')
    for (const message of messages) expect(drawer().getByText(message)).toBeTruthy()
    for (const [name, value] of [['Чистая прибыль на штуку', '-125,00 ₽'], ['ROI', '-25%']]) {
      expect(result(name).textContent).toBe(value)
      expect(result(name).classList.contains('is-negative')).toBe(true)
    }
  }
})

// allureid: f0df9f16-1cd9-4d1b-932a-f9be8fe4b22d
it('не дополняет неполные calculator_values из values', async () => {
  // Given
  await show({ calculator_values: { fulfillment_cost: 0 }, values: { purchase_price: 555, fulfillment_cost: 40 }, result: { roi: 0 } })
  // When
  for (const detailed of [false, true]) {
    if (detailed) toggle()
    // Then
    expect(field('Затраты на ФФ')).toHaveProperty('value', '0')
    expect(field('Закупочная стоимость')).toHaveProperty('value', '—')
    expect(result('Чистая прибыль на штуку').textContent).toBe('—')
    expect(result('ROI').textContent).toBe('0%')
    expect(result('ROI').classList.contains('is-negative')).toBe(false)
  }
})

// allureid: 4c6a24e4-1862-4289-b251-9d95908d2615
it('выбирает calculator_result независимо от наличия calculator_values', async () => {
  // Given
  await show({ values: { purchase_price: 470 }, calculator_result: { margin: 17 }, result: { margin: 888, roi: 80 } })
  // When
  for (const detailed of [false, true]) {
    if (detailed) toggle()
    // Then
    expect(field('Закупочная стоимость')).toHaveProperty('value', '470')
    expect(result('Чистая прибыль на штуку').textContent).toBe('17,00 ₽')
    expect(result('ROI').textContent).toBe('—')
  }
})

// allureid: c241580f-b8d0-4167-b7cc-9142029956d0
it('сообщает об отсутствии товара при пустом ответе 200', async () => {
  // Given
  await show()
  // When
  const card = drawer()
  // Then
  expect(card.getByRole('alert').textContent).toBe('Товар не найден.')
  expect(card.queryByText(/Повторить|Расчёт чистой прибыли|История по дням/)).toBeNull()
  fireEvent.click(card.getByLabelText('Закрыть'))
  expect(screen.getByRole('button', { name: aName })).toBeTruthy()
})

// allureid: 47387964-de11-4c4a-8cc0-5b1c9e701235
it('открывает макет и переключает вкладки без запросов карточки', async () => {
  // Given
  vi.stubEnv('VITE_YANDEX_CALCULATOR_LIVE', '0')
  const calls = network(url => url.searchParams.has('article') ? Response.error() : undefined)
  open()
  await screen.findByRole('button', { name: aName })
  calls.mockClear()
  // When
  await openCard()
  const card = drawer()
  expect(card.getByText('Демонстрационные данные')).toBeTruthy()
  const market = card.getByRole('link', { name: 'Карточка товара на ЯМ в новой вкладке' })
  expect(market.getAttribute('href')).toBe('https://market.yandex.ru/product/12345?sku=67890')
  expect(market.getAttribute('target')).toBe('_blank')
  expect(market.textContent).toBe('Карточка товара ↗')
  expect(card.getByText('Расчёт чистой прибыли')).toBeTruthy()
  const price = field('Цена без СПП')
  expect(price).toHaveProperty('readOnly', false)
  fireEvent.focus(price)
  expect(price).toHaveProperty('value', '2 000')
  fireEvent.change(price, { target: { value: '2 500.75' } })
  expect(price).toHaveProperty('value', '2 500.75')
  fireEvent.change(price, { target: { value: '2500,7x' } })
  expect(price).toHaveProperty('value', '2 500.75')
  fireEvent.change(price, { target: { value: '2500,75' } })
  fireEvent.blur(price)
  for (const name of ['Пересчитать', 'Сохранить цену']) {
    const button = card.getByRole('button', { name })
    expect(button).toHaveProperty('disabled', false)
    fireEvent.click(button)
  }
  expect(price).toHaveProperty('value', '2 500,75')
  expect(field('Цена с СПП')).toHaveProperty('value', '1 800')
  expect(result('Чистая прибыль на штуку').textContent).toBe('400,00 ₽')
  toggle()
  expect(result('Общий ДРР').textContent).toBe('6%')
  const volume = field('Объём')
  fireEvent.focus(volume)
  fireEvent.change(volume, {target: {value: '1234567,0'}})
  expect(volume).toHaveProperty('value', '1 234 567,0')
  fireEvent.blur(volume)
  const editable = [
    'Цена без СПП', 'Цена с СПП', 'Цена с картой Пэй', 'Новый минимум',
    'Закупочная стоимость', 'Затраты на ФФ', 'ДРР с выкупом', 'Процент выкупа', 'Реклама на один выкуп',
    'Скидка СПП', 'Скидка Пэй', 'НДС', 'УСН', 'Комиссия ЯМ', 'Комиссия ЯМ, сумма', 'Комиссия компании',
    'Приём платежа (Эквайринг 2)', 'Перевод платежа (Эквайринг 1)', 'Потери', 'Утилизация',
    'Логистика на один выкуп', 'Доставка покупателю', 'Средняя миля', 'Прочая доставка',
    'Транзит', 'Возвраты', 'Объём', 'Целевое значение',
  ]
  for (const name of editable) {
    const input = card.getByRole('textbox', { name, exact: true })
    expect(input).toHaveProperty('readOnly', false)
    expect(input).toHaveProperty('disabled', false)
  }
  for (const name of ['Текущий минимум', 'Хранение', 'НДС, сумма', 'Комиссия компании, сумма',
    'Маршрут', 'Оценка', 'Пояснение к логистике']) {
    expect(card.getByRole('textbox', { name, exact: true })).toHaveProperty('readOnly', true)
  }
  expect(card.getByRole('heading', { name: 'Логистика' })).toBeTruthy()
  fireEvent.click(card.getByRole('tab', { name: 'Параметры 1С' }))
  expect(card.getByText('Параметры расчёта')).toBeTruthy()
  fireEvent.click(card.getByRole('tab', { name: 'Экономика' }))
  // Then
  expect(card.queryByLabelText('Нет фотографии')).toBeNull()
  expect(card.queryByRole('img')).toBeNull()
  fireEvent.click(card.getByLabelText('Закрыть'))
  await openCard()
  expect(field('Цена без СПП')).toHaveProperty('value', '2 000')
  expect(calls).not.toHaveBeenCalled()
})

// allureid: 702daec7-0d7c-412c-95ea-8f5cdb773311
it('переключает модели в макете без запросов карточки', async () => {
  // Given
  vi.stubEnv('VITE_YANDEX_CALCULATOR_LIVE', '0')
  const calls = network()
  open()
  await screen.findByRole('button', { name: aName })
  calls.mockClear()
  // When
  await openCard()
  const card = drawer()
  const model = () => card.getByRole('combobox', { name: 'Модель работы' })
  for (const value of ['FBS', 'FBY']) {
    fireEvent.change(model(), { target: { value } })
    expect(model()).toHaveProperty('value', value)
  }
  fireEvent.click(card.getByRole('tab', { name: 'Параметры 1С' }))
  fireEvent.click(card.getByRole('tab', { name: 'Экономика' }))
  // Then
  expect(card.getByText('Демонстрационные данные')).toBeTruthy()
  expect(model()).toHaveProperty('value', 'FBY')
  expect(calls).not.toHaveBeenCalled()
})
