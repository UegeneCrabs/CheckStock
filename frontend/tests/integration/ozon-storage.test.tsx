import { act, cleanup, render, screen, waitFor } from '@testing-library/react'
import { userEvent } from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import '../../../static/economics/ozon/history-bars.js'
import { ProductDrawer } from '../../src/ozon/ProductDrawer'
import { resetOzon } from '../../src/ozon/store'
import { card, date, fortnight, legacy, month, storageApi, week } from '../fixtures/ozon-storage.mjs'
import { requestPath } from '../fixtures/request-path'

const average = /(?:оценк|средн).*хранени|хранени.*(?:средн|магазин)/i
const preferences = 'checkstock.unit-economics-ozon.chart.1'
const original = Object.getOwnPropertyDescriptors(HTMLDialogElement.prototype)

beforeEach(() => {
  vi.stubGlobal('matchMedia', () => ({matches: false, addEventListener: vi.fn(), removeEventListener: vi.fn()}))
  HTMLDialogElement.prototype.show = HTMLDialogElement.prototype.showModal = function () {this.open = true}
  HTMLDialogElement.prototype.close = function () {this.open = false}
  localStorage.setItem(preferences, JSON.stringify({
    days: 14, bars: ['orders_count'], series: ['margin_percent', 'margin'], priceSeriesVersion: 1,
  }))
})
afterEach(() => {
  cleanup()
  resetOzon()
  localStorage.removeItem(preferences)
  for (const key of ['show', 'showModal', 'close'] as const) {
    if (original[key]) Object.defineProperty(HTMLDialogElement.prototype, key, original[key])
    else Reflect.deleteProperty(HTMLDialogElement.prototype, key)
  }
  vi.unstubAllGlobals()
})

async function flush() {
  await waitFor(() => expect(document.querySelector('[aria-label="Пересчитываем маржу"]')).toBeNull(), {timeout: 5000})
}

async function showCard(points: object, source = 'fbs') {
  const api = storageApi(source, points)
  vi.stubGlobal('fetch', (input: string, options?: RequestInit) => api.fetch(requestPath(input), options))
  const user = userEvent.setup({delay: null})
  const view = render(<ProductDrawer product={card} userId={1} period="" onClose={vi.fn()} openProduct={vi.fn()} />)
  await user.click(await screen.findByRole('switch', {name: 'Подробный расчёт'}))
  await flush()
  const storage = screen.getByRole('textbox', {name: /Хранение на штуку/}) as HTMLInputElement
  const purchase = screen.getByRole('textbox', {name: 'Закупка'}) as HTMLInputElement
  const price = screen.getByRole('textbox', {name: /Цена с учётом акции/}) as HTMLInputElement
  const reset = screen.getByRole('button', {name: 'Сбросить'})
  const hint = () => storage.closest('label')!.textContent
  const profit = () => screen.getByText('Чистая прибыль на штуку').parentElement!.querySelector('strong')?.textContent
  async function change(input: HTMLInputElement, value: string, keyboard = false) {
    if (keyboard) {
      screen.getByRole('textbox', {name: 'Комиссия Ozon FBO'}).focus()
      await user.tab()
      expect(document.activeElement).toBe(input)
    } else await user.click(input)
    await user.keyboard('{Control>}a{/Control}{Delete}' + value)
    await user.tab()
    await flush()
  }
  async function select(days: number) {
    await user.click(screen.getByRole('button', {name: days + ' дней'}))
    await flush()
    const graph = screen.getByRole('group', {name: 'Динамика товара за ' + days + ' дней'})
    const targets = graph.querySelectorAll<SVGRectElement>('rect[tabindex]')
    expect(targets.length).toBe(days)
    function values(back: number) {
      const area = document.querySelector('.ozon-chart-values')!
      expect(area.querySelector('strong')?.textContent).toBe(date(back))
      const rows = [...area.querySelectorAll('span')].map(node => node.textContent ?? '')
      expect(rows.find(text => text.includes('Заказы API'))).not.toMatch(/хранени|логистик/i)
      return rows.filter(text => !text.includes('Заказы API'))
    }
    async function day(back: number) {
      const index = days - 1 - back
      const target = targets[index]
      expect(target.getAttribute('aria-label')).toBe(date(back))
      await user.hover(target)
      const rows = values(back)
      await user.unhover(target)
      await act(async () => {
        if (index) targets[index - 1].focus()
        else screen.getByRole('button', {name: '30 дней'}).focus()
      })
      await user.tab()
      expect(document.activeElement).toBe(target)
      expect(values(back)).toEqual(rows)
      return rows
    }
    return {day, graph}
  }
  return {api, user, storage, price, purchase, reset, change, profit, hint, select, view}
}

function check(rows: string[], profit: RegExp, percent: RegExp, storage: boolean, logistics: boolean) {
  expect(rows).toHaveLength(2)
  expect(rows.find(text => text.startsWith('Прибыль'))).toMatch(profit)
  expect(rows.find(text => text.startsWith('Факт. маржа'))).toMatch(percent)
  for (const text of rows) {
    expect(average.test(text), text).toBe(storage)
    expect(/тарифная оценка логистики/i.test(text), text).toBe(logistics)
  }
}

// allureid: fb235158-1a4d-431b-9268-45ff380d1f4b
test('7 дней · средняя относится только ко вчерашней прибыли и марже', async () => {
  // Given
  const page = await showCard(week)
  // When
  const chart = await page.select(7)
  const yesterday = await chart.day(1)
  const today = await chart.day(0)
  await page.select(14)
  const again = await page.select(7)
  // Then
  expect(await again.day(1)).toEqual(yesterday)
  expect(yesterday.every(text => text.includes('неполные данные'))).toBe(true)
  check(today, /660 ₽/, /33 %/, false, true)
  check(yesterday, /635,3 ₽/, /31,77 %/, true, false)
})

// allureid: 2c381050-c773-445d-86ab-2636d061d1cb
test('14 дней · обе оценки, разрыв и устаревшие данные', async () => {
  // Given
  const page = await showCard(fortnight)
  await page.select(7)
  // When
  const chart = await page.select(14)
  const estimated = await chart.day(10)
  const gap = await chart.day(9)
  const stale = await chart.day(8)
  await page.select(30)
  const again = await page.select(14)
  // Then
  expect(await again.day(10)).toEqual(estimated)
  for (const series of ['margin', 'margin_percent']) {
    expect(again.graph.querySelectorAll('line.is-' + series)).toHaveLength(11)
  }
  check(gap, /—/, /—/, false, false)
  check(stale, /650 ₽/, /32,5 %/, false, false)
  expect(stale.every(text => text.includes('данные устарели'))).toBe(true)
  check(estimated, /635,3 ₽/, /31,77 %/, true, true)
})

// allureid: 6cca286c-7dcd-432c-9f6b-f19f813f4fd4
test('30 дней · нулевая средняя и убыток без выкупов', async () => {
  // Given
  const page = await showCard(month)
  // When
  const chart = await page.select(30)
  const first = await chart.day(29)
  const second = await chart.day(28)
  await page.select(7)
  const again = await page.select(30)
  // Then
  expect(await again.day(29)).toEqual(first)
  check(second, /[−-]40 ₽/, /—/, false, false)
  check(first, /660 ₽/, /33 %/, true, false)
})

// allureid: 3d07beaf-8d95-4afe-979d-288fbc2597e0
test('Старые данные сохраняют хранение и отдельную пометку логистики', async () => {
  // Given
  const page = await showCard(legacy, 'legacy')
  // When
  await page.change(page.price, '1100')
  const chart = await page.select(7)
  // Then
  expect(page.storage.value).toBe('6')
  expect(page.hint()).not.toMatch(/FBS|средн|оценка/i)
  expect(page.api.calculations.at(-1).values.storage_fbs_only_zero ?? false).toBe(false)
  check(await chart.day(0), /648 ₽/, /32,4 %/, false, true)
})

// allureid: fd7472f6-85a9-4fe9-aa25-7b235833ef4f
test('FBS · очистка восстанавливает ноль, сброс отменяет все правки', {timeout: 25_000}, async () => {
  // Given
  const {price, purchase, profit, storage, api, user, reset, change, hint, view} = await showCard(week)
  // When
  for (const keyboard of [true, false]) {
    expect(storage.value).toBe('0')
    expect(hint()).toMatch(/FBS/)
    await change(price, '1100')
    await change(purchase, '410')
    expect(api.calculations.every(({values}) => values.storage_fbs_only_zero === true)).toBe(true)
    expect(storage.value).toBe('0')
    expect(profit()).toMatch(/^420 ₽/)
    await change(storage, '15.50', keyboard)
    expect(profit()).toMatch(/^404,5 ₽/)
    await change(price, '1150')
    expect(Number(storage.value)).toBe(15.5)
    expect(profit()).toMatch(/^454,5 ₽/)
    await change(storage, '', keyboard)
    // Then
    expect([storage.value, purchase.value, price.value]).toEqual(['0', '410', '1150'])
    expect(profit()).toMatch(/^470 ₽/)
    expect(hint()).toMatch(/FBS/)
    expect(hint()).not.toMatch(/вручную|средн|оценка/i)
    if (keyboard) {
      reset.focus()
      await user.keyboard('{Enter}')
    } else await user.click(reset)
    await flush()
    expect([storage.value, purchase.value, price.value]).toEqual(['0', '400', '1000'])
  }
  expect(api.unexpected).toEqual([])
  view.unmount()
  const reopened = await showCard(week)
  expect([reopened.storage.value, reopened.purchase.value, reopened.price.value]).toEqual(['0', '400', '1000'])
})

// allureid: 50516966-00d9-4d2b-a202-706d2ad70d6e
test('Средняя по магазину возвращается после удаления ручного нуля', {timeout: 12_000}, async () => {
  // Given
  const {storage, price, hint, user, change, select} = await showCard(week, 'average')
  expect(storage.value).toBe('12.35')
  expect(hint()).toMatch(average)
  // When
  await change(storage, '0')
  await change(price, '1100')
  expect(storage.value).toBe('0')
  expect(hint()).not.toMatch(/оценка|средн|магазин/i)
  await change(storage, '', true)
  // Then
  expect([storage.value, price.value]).toEqual(['12.35', '1100'])
  expect(hint()).toMatch(average)
  expect(hint()).not.toMatch(/вручную/i)
  await user.click(screen.getByRole('tab', {name: 'Параметры'}))
  const notes = screen.getByText('Параметры сегодняшнего расчёта').parentElement!.textContent
  expect(notes).not.toMatch(/storage_estimated/)
  expect(notes).toMatch(average)
  await user.click(screen.getByRole('tab', {name: 'История'}))
  check(await (await select(7)).day(1), /635,3 ₽/, /31,77 %/, true, false)
})

// allureid: 6b0ddd49-9601-48ae-9c2d-69f391077e75
test('Ошибка 422 не подтверждает сумму, после исправления очистка возвращает FBS', {timeout: 12_000}, async () => {
  // Given
  const {storage, purchase, profit, api, change, hint} = await showCard(week)
  await change(purchase, '410')
  // When
  await change(storage, '15')
  expect(profit()).not.toMatch(/^305 ₽/)
  expect(screen.getByRole('alert').textContent).toMatch(/проверьте введённые данные/i)
  await change(storage, '16')
  expect(storage.value).toBe('16')
  expect(profit()).toMatch(/^304 ₽/)
  expect(screen.queryByRole('alert')).toBeNull()
  await change(storage, '', true)
  // Then
  expect([storage.value, purchase.value]).toEqual(['0', '410'])
  expect(profit()).toMatch(/^320 ₽/)
  expect(hint()).toMatch(/FBS/)
  expect(api.unexpected).toEqual([])
})
