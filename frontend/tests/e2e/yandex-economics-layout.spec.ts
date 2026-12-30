import { expect, test } from '@playwright/test'
import type { Locator, Page } from '@playwright/test'
import type { Coverage } from '../../src/ozon/api'
import { assignToggle, choosePeriod, flag, legacy, personalApi, startSession, yandexFlag } from './redirect-fixtures'
import { storageApi } from '../fixtures/ozon-storage.mjs'

const path = '/sales/unit-economics-1c/yandex-market'
const api = legacy + '/static/checkstock-ui/api/v2' + path
const marketplaceApi = legacy + '/static/checkstock-ui/api/v2/marketplaces/yandex-market'
const catalogApi = marketplaceApi + '/products'
const turnoverApi = marketplaceApi + '/turnover'
const yandexComments = legacy + '/static/checkstock-ui/api/unit-economics-1c/product-comments/YANDEX%20MARKET'
const contextPath = legacy + '/static/checkstock-ui/api/ui/context'
const mobile = { width: 390, height: 844 }
const title = 'Светильник настольный с регулируемой яркостью и сенсорным управлением'
const products = Array.from({ length: 101 }, (_, i) => ({
  store_slug: i === 1 ? 'south' : 'north', article: i < 2 ? 'SKU-01' : 'SKU-' + (i + 1),
  barcode: String(2000000000000 + i), name: i === 0 ? title : 'Фонарь ' + (i + 1),
  image_url: i === 0 ? '/static/lamp.svg' : null, is_new: i === 0, rating: 4.8, reviews_count: 21,
}))
const values = { seller_price: 1200, buyer_price: 1000, pay_price: 950, purchase_price: 500,
  commission_percent: 10, plan_drr: 8, buyout_percent: 90, advertising_per_buyout: 50, fulfillment_cost: 20 }
const history = [1, 2, 3].map(day => ({
  day: '2026-10-0' + day, orders_count: day, expected_buyouts: day, advertising_spend: 10, profit: 20,
}))

type TurnoverRow = {store_slug: string; article: string; economics_7d?: {turnover?: number | null}}
function turnoverJson(rows: TurnoverRow[], params: URLSearchParams) {
  return {
    ok: true, turnovers: rows.map(row => ({store_slug: row.store_slug, product_key: row.article,
      turnover: row.economics_7d?.turnover ?? null, turnover_coverage: null})),
    period_days: Number(params.get('period_days') ?? 7), period_mode: params.has('date_from') ? 'custom' : 'preset',
    period_from: params.get('date_from') ?? '2026-09-27', period_to: params.get('date_to') ?? '2026-10-03',
  }
}

function mockTurnover(page: Page, rows: TurnoverRow[]) {
  return page.route(turnoverApi + '**', route => route.fulfill({ json: turnoverJson(rows, new URL(route.request().url()).searchParams) }))
}

async function mockTable(page: Page, offset = 0) {
  const rows = products.slice(2)
  rows.splice(offset, 0, products[0], products[1])
  await page.route('**/lamp.svg', route => route.fulfill({ contentType: 'image/svg+xml',
    body: '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 70 90"><path fill="#4476af" d="M12 38L26 10H44L58 38H38V72H52V78H18V72H32V38Z"/></svg>' }))
  await page.route(yandexComments, route => route.fulfill({ json: { comments: [] } }))
  await page.route(contextPath, route => route.fulfill({ json: { ok: true,
    stores: ['north', 'south'].map(slug => ({ slug, name: slug, marketplaces: ['YANDEX MARKET'] })) } }))
  await page.route(catalogApi, route => route.fulfill({ json: { ok: true, products: [
    ...products.slice().reverse(), { article: 'extra', store_slug: 'north', name: 'Лишний' },
  ] } }))
  await mockTurnover(page, rows.map((row,index) => ({...row,economics_7d:{turnover:12345678.9 - index}})))
  await page.route(api + '/stock', route => route.fulfill({ json: { ok: true, stock: products.map((item, i) => ({
    ...item, sellable: i === 2 ? null : i, inbound: i === 2 ? 5 : 0, inbound_partial: i === 2,
    inbound_message: 'Нет данных за 01.10.2026',
  })).sort((a, b) => a.store_slug.localeCompare(b.store_slug)) } }))
  await page.route(api + '/calculations**', route => {
    const params = new URL(route.request().url()).searchParams
    const detail = params.has('article')
    const calculations = rows.filter(item => !detail ||
      (item.article === params.get('article') && item.store_slug === params.get('store'))).map(item => {
      const i = products.indexOf(item)
      const margin = i < 3 ? [-125.5, 0, null][i] : 50
      const buyer = i === 1 ? 900 : 1000
      return {
        article: item.article, store_slug: item.store_slug, price: { with_spp: buyer },
        price_check: { ...values, buyer_price: buyer, buyer_estimated: i === 0 },
        current_economics: { margin, roi: -25.1 }, advertising: { delivered: 1 },
        economics_7d: { margin, turnover: i === 3 ? 12345678.90 : 900 },
        ym_economics: detail ? { scheme: 'FBY', values: { ...values, buyer_price: buyer },
          result: { margin, roi: -25.1, costs: { purchase: 500 } }, history } : undefined,
      }
    })
    return route.fulfill({ json: { ok: true, calculations, period_days: Number(params.get('period_days') ?? 7),
      period_mode: params.has('date_from') ? 'custom' : 'preset',
      period_from: params.get('date_from') ?? '2026-09-27', period_to: params.get('date_to') ?? '2026-10-03' } })
  })
}

const widths = [1440, 1920, 390, 760, 761, 1600, 1601, 1650, 1651]
const viewport = (width: number) => ({ width, height: width === 390 ? 844 : width === 1920 ? 1080 : width === 2560 ? 1440 : 900 })

test.beforeEach(async ({ browser, baseURL, page }) => {
  await assignToggle(browser, baseURL!, yandexFlag, [2])
  await startSession(page, baseURL!, 'a')
})

async function openTable(page: Page, offset = 0) {
  await mockTable(page, offset)
  await page.goto(path + '?period_days=7')
  await expect(page.getByText('Итого · 101')).toBeVisible()
  await expect(page.locator('tbody .economics-skeleton')).toHaveCount(0)
  await page.evaluate(() => document.fonts.ready)
}

// allureid: 6ffc136f-727c-4905-a4e6-51a8aadb6984
test('плотность таблицы и размеры миниатюр соответствуют эталону', async ({ page }) => {
  // Given
  await openTable(page)
  const store = page.getByRole('combobox', { name: 'Магазин' })
  await expect(store).toHaveCSS('appearance', 'base-select')
  expect.soft(await store.evaluate(el => getComputedStyle(el).alignItems)).toBe('center')
  const rowColors = await page.locator('tbody tr').evaluateAll(rows => rows.slice(0, 3).map(row =>
    [...new Set(Array.from(row.querySelectorAll('td'), cell => getComputedStyle(cell).backgroundColor))]))
  expect.soft(rowColors).toEqual([['rgb(255, 255, 255)'], ['rgb(243, 244, 246)'], ['rgb(255, 255, 255)']])
  const totals = await page.locator('.ue1c-totals-row th').evaluateAll(cells =>
    new Set(cells.map(cell => getComputedStyle(cell).backgroundColor)).size)
  expect.soft(totals).toBe(1)
  const photos = page.locator('tbody .ue1c-product-thumb')
  expect.soft(await photos.first().evaluate(el => getComputedStyle(el).backgroundImage)).toBe('none')
  await expect(photos.nth(1).getByLabel('Нет фотографии')).toBeVisible()
  expect.soft(await photos.first().locator('img').evaluate(img => getComputedStyle(img).objectFit)).toBe('contain')
  const partialRow = page.locator('tbody tr').nth(2)
  await partialRow.locator('.ue1c-col-current').first().hover()
  const colors = await partialRow.locator('td').evaluateAll(cells =>
    [...new Set(cells.map(cell => getComputedStyle(cell).backgroundColor))])
  expect.soft(colors).toEqual(['rgb(233, 238, 246)'])
  await store.click()
  await store.getByRole('option', { name: 'south' }).click()
  await expect(page.getByText('Итого · 1', { exact: true })).toBeVisible()
  await store.selectOption('')
  const comments = page.getByRole('columnheader', { name: 'Комментарии', exact: true })
  const handle = comments.getByRole('button', { name: 'Изменить ширину · Комментарии' })
  const initial = (await comments.boundingBox())!.width
  expect(initial).toBeLessThan(155)
  await handle.hover()
  await page.mouse.down()
  const box = (await handle.boundingBox())!
  await page.mouse.move(box.x + box.width / 2 + 80, box.y + 10)
  await page.mouse.up()
  expect((await comments.boundingBox())!.width).toBeCloseTo(initial + 80, 0)
  await expect(comments).toHaveAttribute('aria-sort', 'none')
  await handle.press('ArrowLeft')
  expect((await comments.boundingBox())!.width).toBeCloseTo(initial + 70, 0)
  for (const width of [1440, 1920, 390]) {
    // When
    await page.setViewportSize(viewport(width))
    const height = (selector: string) => page.locator(selector).first().evaluate(e => e.getBoundingClientRect().height)
    const overflow = await page.locator('.ue1c-subhead-row th').evaluateAll(cells => cells.filter(cell => {
      const bounds = cell.getBoundingClientRect()
      return [...cell.querySelectorAll('.tf-th-label, button')].some(item => {
        const rect = item.getBoundingClientRect()
        return rect.top < bounds.top - 1 || rect.bottom > bounds.bottom + 1
      })
    }).map(cell => cell.getAttribute('aria-label')))
    expect.soft(overflow).toEqual([])

    // Then
    for (const selector of ['.ue1c-segments', 'input[type=search]', '.ue1c-toolbar > select', '.ue1c-period-select .cs-trigger', '.ue1c-column-settings > button'])
      expect.soft(await height(selector), selector).toBe(22)
    expect.soft(await height('thead tr')).toBeLessThanOrEqual(30)
    expect.soft(await height('thead tr:nth-child(2)')).toBeLessThanOrEqual(43)
    expect.soft(await height('thead tr:last-child')).toBeLessThanOrEqual(16)
    await expect(page.locator('.ue1c-subhead-row th').first()).toHaveCSS('font-size', '12px')
    expect(await height('.economics-column-actions svg')).toBeLessThan(12)
    expect.soft(await height('tbody tr'), String(width)).toBeLessThanOrEqual(width === 1920 ? 65 : 62)
    expect.soft(await height('.ue1c-table-footer')).toBeLessThanOrEqual(width === 390 ? 50 : 31)
    const thumb = await page.locator('.ue1c-product-thumb').first().boundingBox()
    expect(Math.round(thumb!.width)).toBe(width === 390 ? 56 : width === 1440 ? 48 : 76)
  }
})

// allureid: d91aa8e7-f983-489b-b65b-2055c3ec8f8d
test('границы колонок совпадают при прокрутке и смене ширины', async ({ page }) => {
  // Given
  await openTable(page)
  const wrap = page.locator('.ue1c-table-wrap')
  await expect(page.getByRole('button', { name: title })).toHaveAttribute('title', title)
  for (const width of [...widths, ...widths.slice(3).reverse()]) {
    // When
    await page.setViewportSize(viewport(width))
    const errors = await wrap.evaluate(box => {
      const table = box.querySelector('table')!
      const [groups, labels, totals] = table.tHead!.rows
      const cells = table.tBodies[0].rows[3].cells
      const errors = new Set<string>()
      const rect = (e: Element) => e.getBoundingClientRect()
      const left = (e: Element) => rect(e).left
      const right = (e: Element) => rect(e).right
      if (document.documentElement.scrollWidth > innerWidth || box.scrollHeight <= box.clientHeight ||
          (innerWidth <= 1440 && box.scrollWidth <= box.clientWidth)) errors.add('прокрутка')
      for (const x of [0, .5, 1, .5]) {
        box.scrollLeft = x * (box.scrollWidth - box.clientWidth)
        for (const y of [0, .5, 1, 0]) {
          box.scrollTop = y * box.scrollHeight
          if (Math.abs(rect(groups).top - rect(box).top) > 1) errors.add('шапка')
          let index = 0
          for (const group of groups.cells) {
            if (left(group) !== left(cells[index]) || right(group) !== right(cells[index + group.colSpan - 1]))
              errors.add(group.innerText)
            index += group.colSpan
          }
          for (const [i, cell] of Array.from(cells).entries()) {
            const label = i < 3 ? groups.cells[i] : labels.cells[i - 3]
            for (const e of [label, totals.cells[i]]) {
              if (left(e) !== left(cell) || right(e) !== right(cell)) errors.add(label.innerText)
            }
            if (cell.scrollWidth > cell.clientWidth + 1) errors.add(cell.innerText)
          }
          if (x === 1 && right(cells[0]) > left(cells[cells.length - 1])) errors.add('последняя колонка')
        }
      }
      return [...errors]
    })

    // Then
    expect.soft(errors, String(width)).toEqual([])
  }
})

// allureid: 6700c2be-6094-4483-ac21-da1b713dfd0d
test('диапазон и панель колонок доступны вместе на всех ширинах', async ({ page }) => {
  // Given
  await openTable(page)
  const apply = page.getByText('Применить')
  const columns = page.getByRole('button', { name: 'Колонки' })
  await page.getByRole('searchbox').focus()
  for (const name of ['Магазин', 'Все', 'Товары в минус', 'Новинки', 'Период экономики']) {
    await page.keyboard.press('Tab')
    await expect(page.locator(':focus')).toHaveAccessibleName(name)
  }
  await page.keyboard.press('Tab')
  await expect(page.locator(':focus')).toHaveAccessibleName('Начало периода')
  await page.getByLabel('Конец периода', { exact: true }).clear()
  await page.getByLabel('Начало периода', { exact: true }).fill('01.10.2026')
  await expect(apply).toBeDisabled()

  // When
  await page.getByLabel('Конец периода', { exact: true }).fill('03.10.2026')
  await columns.press('Enter')

  // Then
  for (const width of [1120, 1282, ...widths]) {
    await page.setViewportSize(viewport(width))
    const calendars = page.getByRole('button', { name: /Открыть календарь/ })
    for (const control of [apply, columns, calendars.first(), calendars.last(), page.getByLabel('Остатки', { exact: true })])
      await expect(control).toBeInViewport({ ratio: 1 })
    await expect(page.locator('.ue1c-column-panel input[type=checkbox]:enabled')).toHaveCount(7)
  }
  const firstGroup = page.locator('.ue1c-group-row th').nth(1)
  await page.getByRole('button', { name: 'Ниже' }).first().click()
  await expect(firstGroup).toHaveAttribute('data-column-group', 'comments')
  await expect(page.locator('tbody tr').first().locator('td').nth(1)).toHaveClass('ue1c-col-comments')
  await page.getByRole('button', { name: 'Выше' }).nth(1).click()
  await expect(firstGroup).toHaveAttribute('data-column-group', 'newness')
  await columns.press('Enter')
  // Смена адреса запускает штатную перепроверку флага независимо от расчёта.
  await mockTurnover(page, products.map((row,index) => ({...row,
    economics_7d:{turnover:index === 3 ? 12345678.9 : 900}})))
  const refreshed = page.waitForResponse(response => new URL(response.url()).pathname === personalApi)
  await apply.click()
  await refreshed
  await expect(page).toHaveURL(/date_from=2026-10-01&date_to=2026-10-03/)
  await expect(page.locator('thead').getByText(/2026-10-01 — 2026-10-03/)).toHaveCount(2)
  await expect(page.locator('tbody .economics-skeleton')).toHaveCount(0)
  const requests: string[] = []
  page.on('request', request => requests.push(request.url()))
  const rows = await page.locator('tbody').textContent()
  const help = page.getByRole('button', { name: 'Маржа на шт., ₽', exact: true })
  await help.click()
  await expect(page.getByText(/Потенциальная чистая прибыль/)).toBeVisible()
  await page.keyboard.press('Escape')
  const heading = page.getByRole('columnheader', { name: 'ТО, ₽', exact: true })
  const sort = heading.getByRole('button', { name: 'Сортировка · ТО, ₽' })
  const trigger = heading.getByRole('button', { name: 'Фильтр · ТО, ₽' })
  await expect(trigger).toHaveCSS('background-color', 'rgba(0, 0, 0, 0)')
  const normal = await heading.evaluate(node => getComputedStyle(node).backgroundColor)
  await sort.hover()
  await expect(sort).toHaveCSS('background-color', 'rgba(0, 0, 0, 0)')
  await expect(heading).not.toHaveCSS('background-color', normal)
  const centers = await heading.locator('.tf-th-label, button svg').evaluateAll(nodes =>
    nodes.map(node => node.getBoundingClientRect().top + node.getBoundingClientRect().height / 2))
  expect(centers).toHaveLength(3)
  expect(Math.max(...centers) - Math.min(...centers)).toBeLessThan(2)
  await expect(heading).toHaveAttribute('aria-sort', 'none')
  await sort.click()
  await expect(heading).toHaveAttribute('aria-sort', 'descending')
  await expect(sort).toHaveCSS('background-color', 'rgba(0, 0, 0, 0)')
  await expect(page.locator('tbody tr').first()).toContainText('Фонарь 4')
  await sort.click()
  await expect(heading).toHaveAttribute('aria-sort', 'ascending')
  await expect(sort).toHaveCSS('background-color', 'rgba(0, 0, 0, 0)')
  await expect(page.locator('tbody tr').last()).not.toContainText('Фонарь 4')
  await sort.click()
  await expect(heading).toHaveAttribute('aria-sort', 'none')
  expect(await page.locator('tbody').textContent()).toBe(rows)
  await trigger.click()
  const menu = page.getByRole('dialog', { name: 'Фильтр · ТО, ₽' })
  await menu.getByText('По убыванию').click()
  await expect(heading).toHaveAttribute('aria-sort', 'descending')
  await expect(sort).toHaveCSS('background-color', 'rgba(0, 0, 0, 0)')
  await expect(trigger).not.toHaveClass(/tf-btn--active/)
  await trigger.click()
  await menu.getByText('Сбросить сортировку').click()
  await expect(heading).toHaveAttribute('aria-sort', 'none')
  await trigger.click()
  await menu.getByText('Сбросить', { exact: true }).click()
  await menu.getByRole('searchbox').fill('12345678.90')
  await menu.getByRole('checkbox').check()
  await expect(page.getByText('Итого · 101')).toBeVisible()
  await menu.getByText('OK').click()
  await expect(page.getByText('Итого · 1', { exact: true })).toBeVisible()
  await expect(trigger).toHaveClass(/tf-btn--active/)
  await trigger.click()
  await menu.getByText(/Выбрать все/).click()
  await menu.getByText('OK').click()
  await page.getByRole('button', { name: 'Фильтр · Комментарии' }).click()
  await expect(page.getByRole('checkbox', { name: '(пусто)' })).toBeVisible()
  await page.getByRole('button', { name: 'Отмена' }).click()
  await expect(page.locator('textarea').first()).toBeEnabled()
  await expect(page.getByText('Итого · 101')).toBeVisible()
  expect(await page.locator('tbody').textContent()).toBe(rows)
  expect(requests.filter(url => url.includes('/api/'))).toEqual([])

  await expect(columns.locator('svg')).toHaveCount(1)
  await columns.click()
  const percent = page.getByRole('spinbutton', { name: 'Масштаб шапки в процентах' })
  const plus = page.getByRole('button', { name: 'Увеличить масштаб шапки', exact: true })
  const minus = page.getByRole('button', { name: 'Уменьшить масштаб шапки', exact: true })
  const tablePercent = page.getByRole('spinbutton', { name: 'Масштаб таблицы в процентах' })
  await expect(tablePercent).toHaveValue('100')
  const data = page.locator('tbody .ue1c-col-current').first()
  const fontSize = () => data.evaluate(cell => parseFloat(getComputedStyle(cell).fontSize))
  const header = () => page.locator('thead th, thead button').evaluateAll(nodes => nodes.map(node => {
    const { x, y, width, height } = node.getBoundingClientRect()
    return [x, y, width, height, getComputedStyle(node).fontSize]
  }))
  for (const width of [390, 1052, 1920]) {
    await page.setViewportSize(viewport(width))
    const before = await header()
    const baseSize = await fontSize()
    for (const scale of [50, 120, 200, 100]) {
      await tablePercent.fill(String(scale))
      await tablePercent.press('Enter')
      expect(await fontSize()).toBeCloseTo(baseSize * scale / 100)
      expect(await header(), String(width) + ' / ' + scale + '%').toEqual(before)
      const clipped = await page.locator('tbody tr:first-child td').evaluateAll(cells =>
        cells.filter(cell => cell.scrollWidth > cell.clientWidth + 1).map(cell => cell.textContent))
      expect.soft(clipped, String(width) + ' / ' + scale + '%').toEqual([])
    }
  }
  const initialSize = await fontSize()
  await tablePercent.fill('120')
  await tablePercent.press('Enter')
  await expect(percent).toHaveValue('100')
  await plus.click()
  await expect(percent).toHaveValue('110')
  await minus.click()
  await expect(percent).toHaveValue('100')
  await plus.click({ clickCount: 3 })
  const current = page.locator('.ue1c-subhead-row th[data-column-group="current"]')
  const values = page.locator('tbody tr').first().locator('td[data-column-group="current"]')
  const totals = page.locator('.ue1c-totals-row th[data-column-group="current"]')
  const original = await values.allTextContents()
  const summary = await totals.allTextContents()
  await expect(current.first()).toHaveCSS('font-size', '15.6px')
  await page.getByRole('button', { name: 'Показатели · Текущая экономика' }).click()
  await page.getByRole('button', { name: 'Ниже · Маржа на шт., ₽' }).click()
  await expect(current.first()).toHaveAccessibleName('ROI, %')
  expect(await values.allTextContents()).toEqual([...original].reverse())
  expect(await totals.allTextContents()).toEqual([...summary].reverse())
  await page.getByRole('checkbox', { name: 'Маржа на шт., ₽' }).uncheck()
  await expect(current).toHaveCount(1)
  await expect(page.locator('.ue1c-group-row th[data-column-group="current"]')).toHaveAttribute('colspan', '1')
  await page.reload()
  await expect(page.getByText('Итого · 101')).toBeVisible()
  expect(await values.allTextContents()).toEqual([original[1]])
  await columns.click()
  await expect(percent).toHaveValue('130')
  await expect(tablePercent).toHaveValue('120')
  expect(await fontSize()).toBeCloseTo(initialSize * 1.2)
  await page.getByRole('button', { name: 'Показатели · Текущая экономика' }).click()
  await page.getByRole('checkbox', { name: 'Маржа на шт., ₽' }).check()
  await expect(current.first()).toHaveAccessibleName('ROI, %')
  const options = page.getByRole('group', { name: 'Текущая экономика' }).locator('.ue1c-column-option')
  await options.first().dragTo(options.last())
  await expect(current.first()).toHaveAccessibleName('Маржа на шт., ₽')
  expect(await values.allTextContents()).toEqual(original)
  await percent.fill('90')
  await percent.press('Enter')
  await expect(current.first()).toHaveCSS('font-size', '10.8px')
  await page.setViewportSize(viewport(1315))
  const days = page.getByRole('columnheader', { name: 'Хватит, дней', exact: true })
  for (const scale of ['50', '100', '200']) {
    await percent.fill(scale)
    await percent.press('Enter')
    await columns.click()
    await days.getByRole('button', { name: 'Сортировка · Хватит, дней' }).hover()
    expect(await days.evaluate(cell => {
      const bounds = cell.getBoundingClientRect()
      return [...cell.querySelectorAll('.tf-th-label, button')].every(item => {
        const rect = item.getBoundingClientRect()
        return rect.top >= bounds.top && rect.bottom <= bounds.bottom
      })
    }), scale).toBe(true)
    await columns.click()
  }
})

// allureid: 8092181f-5e96-4d49-b315-c4d5f8cf79ae
test('карточка сохраняет компактный расчёт и доступ к параметрам', async ({ page }) => {
  // Given
  await openTable(page)
  const drawer = page.locator('.ue1c-drawer')
  await page.getByRole('button', { name: title }).click()
  await expect(drawer.getByText('Расчёт чистой прибыли')).toBeVisible()

  for (const width of widths) {
    // When
    await page.setViewportSize(viewport(width))
    await page.getByRole('tab', { name: 'Экономика' }).click()

    // Then
    const box = await drawer.boundingBox()
    expect.soft(box!.width).toBe(width > 1050 ? 550 : width - 8)
    const productName = drawer.getByRole('heading', { name: title, exact: true })
    await expect(productName).toHaveAttribute('title', title)
    await expect(productName).toHaveCSS('white-space', 'nowrap')
    await expect(productName).toHaveCSS('text-overflow', 'ellipsis')
    await expect(drawer.getByRole('link', { name: /Карточка товара на ЯМ|Найти товар на ЯМ/ })).toBeInViewport({ ratio: 1 })
    await expect(drawer.getByLabel('Закрыть')).toBeInViewport({ ratio: 1 })
    expect.soft(await drawer.locator('.ue1c-drawer-tab').first().evaluate(e => e.clientHeight)).toBeLessThanOrEqual(32)
    expect.soft(await drawer.locator('.ue1c-calculator-row').last().evaluate(e => e.clientHeight)).toBeLessThanOrEqual(26)
    await page.getByRole('tab', { name: 'Параметры 1С' }).click()
    await drawer.getByText('Расходы по расчёту').scrollIntoViewIfNeeded()
    await expect(drawer.getByLabel('Закрыть')).toBeInViewport({ ratio: 1 })
    expect.soft(await drawer.locator('.ue1c-drawer-body').evaluate(e => e.scrollWidth - e.clientWidth)).toBe(0)
  }
})

// allureid: 81da2971-7c57-4158-93c3-1e510d8f2e00
test('клавиатура переключает вкладки и возвращает к прокрученной строке', async ({ page }) => {
  // Given
  await page.setViewportSize(mobile)
  await openTable(page, 49)
  await page.getByLabel('Товаров на странице').selectOption('100')
  const button = page.getByRole('button', { name: title })
  const wrap = page.locator('.ue1c-table-wrap')
  const position = () => wrap.evaluate(e => [e.scrollLeft, e.scrollTop])
  await wrap.evaluate(e => { e.scrollLeft = (e.scrollWidth - e.clientWidth) / 2 })
  await button.focus()
  const before = await position()
  expect(before[0]).toBeGreaterThan(0)
  expect(before[1]).toBeGreaterThan(0)

  // When
  await button.press('Enter')
  const close = page.getByLabel('Закрыть', { exact: true })
  await expect(close).toBeFocused()
  await expect(page.locator('.ue1c-drawer-head')).toContainText('north')
  for (const [key, name] of [['Tab', 'Экономика'], ['ArrowRight', 'Параметры 1С'], ['ArrowLeft', 'Экономика'],
    ['End', 'Параметры 1С'], ['Home', 'Экономика']]) {
    await page.keyboard.press(key)
    await expect(page.getByRole('tab', { name, selected: true })).toBeFocused()
    await expect(page.locator(':focus-visible')).not.toHaveCSS('outline-style', 'none')
    await expect(page.getByRole('tabpanel', { name })).toBeVisible()
  }
  await page.locator('.ue1c-drawer-body').evaluate(e => { e.scrollTop = e.scrollHeight })
  await page.keyboard.press('Shift+Tab')
  await expect(close).toBeFocused()
  await page.keyboard.press('Space')

  // Then
  await expect(button).toBeFocused()
  await expect(button).toBeInViewport()
  expect(await position()).toEqual(before)
})

// allureid: 358d6d56-0f6e-4438-aeb8-4a4ee87baa59
test('размер страницы меняет диапазон без пропусков и изменения итогов', async ({ page }) => {
  // Given
  await openTable(page)
  const next = page.getByLabel('Следующая страница')
  const previous = page.getByLabel('Предыдущая страница')
  for (const width of [1440, 390]) {
    await page.setViewportSize(viewport(width))
    for (const size of [20, 50, 100]) {
      // When
      await page.getByLabel('Товаров на странице').selectOption(String(size))
      await expect(previous).toBeDisabled()
      for (let start = 0; start < 101; start += size) {
        if (start) await next.click()

        // Then
        const batch = products.slice(start, start + size)
        await expect(page.locator('.ue1c-product-name')).toHaveText(batch.map(item => item.name))
        await expect(page.getByText('Показано ' + (start + 1) + '–' + (start + batch.length) + ' из 101')).toBeInViewport()
        await expect(page.getByText('Итого · 101')).toBeVisible()
        await expect(page.locator('.ue1c-totals-row th[data-column-group=actual]').last()).toHaveText('101')
      }
      await expect(next).toBeDisabled()
      for (let i = 0; i < Math.floor(100 / size); i++) await previous.click()
      await expect(previous).toBeDisabled()
    }
  }
})

// allureid: 8a259c5d-b698-4390-a56a-060d040b2a2a
test('пустой поиск сбрасывает суммы, очистка возвращает первую страницу', async ({ page }) => {
  // Given
  await openTable(page)
  const search = page.getByRole('searchbox')
  const totals = page.locator('.ue1c-totals-row')
  const initial = await totals.textContent()
  for (const width of [390, 1440]) {
    await page.setViewportSize(viewport(width))
    await page.getByLabel('Следующая страница').click()

    // When
    await search.fill('zz-no-such-sku-9014')

    // Then
    await expect(page.getByText('Ничего не найдено. Измените поиск или фильтр.')).toBeInViewport()
    await expect(page.getByText('Показано 0 товаров')).toBeInViewport()
    await expect(page.locator('tbody .ue1c-product-name')).toHaveCount(0)
    await expect(totals).toHaveText(/^Итого · 0—+$/)
    await expect(page.locator('.ue1c-pagination button:disabled')).toHaveCount(2)
    await search.press('ControlOrMeta+a')
    await search.press('Backspace')
    await expect(page.getByText('Показано 1–20 из 101')).toBeInViewport()
    await expect(totals).toHaveText(initial!)
  }
})

async function delayFailure(page: Page, detail: boolean, message: string) {
  let release!: () => void
  const wait = new Promise<void>(resolve => { release = resolve })
  const requests: string[] = []
  await page.route((detail ? api + '/calculations' : turnoverApi) + '**', async route => {
    const url = new URL(route.request().url())
    if (url.searchParams.has('article') !== detail) return route.fallback()
    requests.push(url.search)
    if (requests.length === 1) {
      await wait
      return route.fulfill({ status: detail ? 503 : 500, json: { ok: false, error: message } })
    }
    if (!detail && requests.length === 2) return route.fulfill({ json: turnoverJson([], url.searchParams) })
    return route.fallback()
  })
  return { release, requests }
}

// allureid: 3f112096-5e27-4432-b1fc-8921336cf6e9
test('на телефоне видны загрузка, ошибка и пустая таблица после повтора ТО', async ({ page }) => {
  // Given
  await page.setViewportSize(mobile)
  await mockTable(page)
  const message = 'Тестовая ошибка товарооборота'
  const { release, requests } = await delayFailure(page, false, message)

  // When
  await page.goto(path + '?period_days=7')
  await expect(page.getByRole('table').locator('tbody td .economics-skeleton').first()).toBeInViewport()
  release()

  // Then
  await expect(page.getByText(message)).toBeInViewport()
  const retry = page.getByText('Повторить', { exact: true })
  await expect(retry).toBeInViewport({ ratio: 1 })
  await retry.press('Enter')
  await expect(page.getByText('Показано 0 товаров')).toBeInViewport()
  await expect(page.getByText(/Ничего не найдено/)).toBeInViewport()
  expect(requests).toEqual(Array(2).fill('?period_days=7&scope=unit_economics'))
  await choosePeriod(page, '14')
  await expect(page.getByText('Итого · 101')).toBeInViewport()
})

// allureid: 1bfeb71e-c8ce-4975-b2af-a7f3547589b7
test('на телефоне после ошибки карточки доступны повтор, история и расходы', async ({ page }) => {
  // Given
  await page.setViewportSize(mobile)
  await openTable(page)
  const message = 'Расчёт временно недоступен. Повторите попытку через несколько минут'
  const { release, requests } = await delayFailure(page, true, message)

  // When
  await page.getByRole('button', { name: title }).click()
  await expect(page.getByText('Загружаем данные товара…')).toBeInViewport()
  release()

  // Then
  await expect(page.getByText(message)).toBeInViewport({ ratio: 1 })
  const retry = page.getByText('Повторить', { exact: true })
  await expect(retry).toBeInViewport({ ratio: 1 })
  await retry.click()
  await page.getByText('История по дням').click()
  expect(requests).toEqual([requests[0], requests[0]])
  expect(Object.fromEntries(new URLSearchParams(requests[0]))).toEqual({
    store: 'north', article: 'SKU-01', period_days: '7',
  })
  await page.getByText('2026-10-01', { exact: true }).scrollIntoViewIfNeeded()
  await page.getByRole('tab', { name: 'Параметры 1С' }).click()
  await page.getByText('Расходы по расчёту').scrollIntoViewIfNeeded()
  await page.getByLabel('Закрыть', { exact: true }).click()
  await expect(page.getByRole('button', { name: title })).toBeInViewport()
})

const ozonPath = '/sales/unit-economics-1c/ozon'
const ozonApi = legacy + '/static/checkstock-ui/api/unit-economics-1c/'
const comments = ozonApi + 'product-comments/OZON'
const ozonRows = products.map((p, i) => ({
  ...p, id: String(i), store_name: p.store_slug, barcode: i === 1 ? null : p.barcode,
  is_new: i === 0, sales_days: i === 0 ? 4 : null, data_issues: [], period_issues: [],
  economics_7d: {turnover: 101 - i, roi: [-5, 0, null][i], margin: 4, roi_purchase_value: 20},
  current_economics: {}, advertising: {drr: [11, 12, 18][i]}, tag_data: {status:'Мало', code:'X7'},
  stock: {fbs:1, fbo:2, fulfillment:3, fulfillment_locations:[{name:'Север',quantity:3}], inbound:5, inbound_partial:true},
}))

async function mockOzon(page: Page) {
  await page.route(contextPath, route => route.fulfill({json: {
    economics_preview:true, stores:['north','south'].map(slug => ({slug,name:slug,marketplaces:['OZON']})),
  }}))
  for (const resource of ['catalog','metrics']) {
    await page.route(ozonApi + 'ozon/' + resource + '**', route => route.fulfill({json: {products:ozonRows}}))
  }
  await page.route(comments, route => route.fulfill({json:{comments:[]}}))
}

async function openOzonCalculator(page: Page) {
  const fixture = storageApi()
  await mockOzon(page)
  await page.route(ozonApi + 'ozon?**', route => route.fulfill({json: {product: {
    ...fixture.product, ...ozonRows[0], current_economics: {margin: -12345678, roi: 0},
  }}}))
  await page.route(ozonApi + 'ozon/history**', async route => route.fulfill({
    json: await (await fixture.fetch(route.request().url())).json(),
  }))
  await page.route(ozonApi + 'ozon/reports/target-price?**', route => route.fulfill({json: {rows: []}}))
  await page.route(ozonApi + 'ozon/category?**', route => route.fulfill({json: {tariff_id: 'T1'}}))
  await page.route(ozonApi + 'ozon/tariffs', route => route.fulfill({json: {items: [
    {id: 'T1', group: 'Очень длинное название категории Ozon', category: 'Длинная категория'.repeat(5), type_name: 'Тариф'},
  ]}}))
  await page.route(ozonApi + 'ozon/prices/limits?**', route => route.fulfill({
    json: {price: 12345678.91, min_price: 0, currency: 'RUB'},
  }))
  await page.goto(ozonPath)
  const opener = page.locator('tbody .ue1c-product-name').first()
  await opener.press('Enter')
  const drawer = page.getByRole('dialog', {name: /Карточка товара/})
  const calculator = drawer.locator('.ue1c-calculator:not(.ozon-history)')
  await expect(calculator).toBeVisible({timeout: 3000})
  return {drawer, calculator, opener, mode: calculator.getByRole('switch', {name: 'Подробный расчёт'})}
}

for (const screen of [
  // allureid: 32e5a578-1f45-4bb3-9691-fca4309002b2
  {width: 390, height: 740},
  // allureid: cfa17ad5-b93c-4ac3-9e88-9863f02bcf00
  {width: 1366, height: 698},
]) {
  test('Ozon · размеры карточки при ' + screen.width, async ({page, browser, baseURL}) => {
    // Given
    await assignToggle(browser, baseURL!, flag, [2])
    await page.setViewportSize(screen)
    const {drawer, calculator, mode} = await openOzonCalculator(page)
    await page.evaluate(() => document.fonts.ready)
    // When
    await mode.press('Space')
    await calculator.getByText('Минимальная цена Ozon', {exact: true}).click()
    // Then
    await expect(drawer.getByRole('separator', {name: /ширина/i})).toHaveCount(0)
    await expect(drawer.locator('[data-block]')).toHaveCount(0)
    await expect(drawer.getByRole('tab')).toHaveText(['Экономика', 'Акции', 'Параметры', 'История', 'Связанные товары'])
    const panel = (await drawer.boundingBox())!
    const header = (await drawer.locator('.ue1c-drawer-head').boundingBox())!
    const tabs = (await drawer.getByRole('tablist').boundingBox())!
    const prices = (await calculator.locator('.ue1c-calculator-inputs').boundingBox())!
    const summary = (await calculator.locator('.ue1c-calculator-results').boundingBox())!
    expect(Math.round(header.width)).toBe(await drawer.evaluate(el => el.clientWidth))
    expect(tabs.y).toBeCloseTo(header.y + header.height)
    expect(tabs.height).toBeGreaterThan(0)
    if (screen.width === 390) {
      expect(panel.width).toBe(await page.locator('.ue1c-page').evaluate(el => el.clientWidth))
      expect(panel.x).toBe(4)
      expect(summary.y).toBeCloseTo(prices.y + prices.height)
    } else {
      expect(panel.x + panel.width).toBeCloseTo(screen.width)
      expect(panel.width).toBeCloseTo(screen.width * 0.39, 1)
      expect(panel.y).toBeGreaterThan(0)
      expect(summary.x).toBeCloseTo(prices.x + prices.width)
    }
    await calculator.getByRole('button', {name: 'Подобрать', exact: true}).click({trial: true})
    await calculator.getByText('Журнал изменения цен').click({trial: true})
  })
}

// allureid: f518f7b2-8eaa-49ff-9ffe-6833fcbaef0f
test('Ozon · Escape восстанавливает фокус после справки и диалога цены', async ({page, browser, baseURL}) => {
  // Given
  await assignToggle(browser, baseURL!, flag, [2])
  const {drawer, calculator, opener, mode} = await openOzonCalculator(page)
  const writes: string[] = []
  await page.route(ozonApi + 'ozon/prices**', route => {
    if (route.request().method() === 'POST') writes.push(route.request().url())
    return route.fulfill({json: {items: [], price_change_in_progress: false}})
  })

  // When
  await mode.press('Space')

  // Then
  await expect(mode).toBeChecked()
  await expect(calculator.getByRole('group', {name: 'Расходы за клики'})).toBeVisible()
  for (const [trigger, dialog] of [
    ['Источники и формулы расчёта', 'Источники и формулы расчёта'],
    ['Пояснение: Расходы за клики', 'Расходы за клики'],
    ['Сохранить цену', 'Изменение цены в Ozon'],
  ]) {
    const button = calculator.getByRole('button', {name: trigger, exact: true})
    if (dialog === 'Расходы за клики') await button.click()
    else await button.press('Enter')
    const modal = page.getByRole('dialog', {name: dialog, exact: true})
    await expect(modal).toBeVisible()
    await page.keyboard.press('Escape')
    await expect(modal).toHaveCount(0)
    await expect(button).toBeFocused()
    await expect(drawer).toBeVisible()
    await expect(mode).toBeChecked()
  }
  await page.keyboard.press('Escape')
  await expect(drawer).toHaveCount(0)
  await expect(opener).toBeFocused()
  expect(writes).toEqual([])
})

// allureid: dc9a996d-add4-4d46-ba20-f29cb4ee873a
test('Ozon · минимум читается при раскрытии и различает ошибку, отсутствие и сумму', async ({page, browser, baseURL}) => {
  // Given
  await assignToggle(browser, baseURL!, flag, [2])
  const {calculator} = await openOzonCalculator(page)
  let release!: () => void
  const gate = new Promise<void>(resolve => {release = resolve})
  const reads: string[] = []
  await page.route(ozonApi + 'ozon/prices/limits?**', async route => {
    reads.push(new URL(route.request().url()).search)
    if (reads.length === 1) {
      await gate
      return route.fulfill({status: 502, json: {}})
    }
    return route.fulfill({json: {price: 1000, min_price: reads.length === 2 ? null : 500, currency: 'RUB'}})
  })

  // When
  expect(reads).toEqual([])
  await calculator.getByText('Минимальная цена Ozon', {exact: true}).click()
  await expect(calculator.getByLabel('Загружаем цены Ozon')).toBeVisible()
  release()

  // Then
  await expect(calculator.getByRole('alert')).toContainText('Не удалось выполнить')
  await calculator.getByRole('button', {name: 'Повторить', exact: true}).click()
  await expect(calculator.getByText('Минимум Ozon · —')).toBeVisible()
  await expect(calculator.getByRole('spinbutton', {name: 'Новый минимум, ₽'})).toHaveCount(0)
  await calculator.getByRole('button', {name: 'Повторить загрузку'}).click()
  await expect(calculator.getByText(/Цена без акций · 1\s000 RUB/)).toBeVisible()
  await expect(calculator.getByText('Минимум Ozon · 500 RUB')).toBeVisible()
  await expect(calculator.getByRole('spinbutton', {name: 'Новый минимум, ₽'})).toHaveValue('500')
  expect(reads).toEqual(Array(3).fill('?store=north&article=SKU-01'))
})

for (const limits of [
  // allureid: 6d9ddff9-ae67-4692-b226-a63bb6e5d830
  {price: 1000, min_price: 0, currency: 'RUB', text: 'Не задан', input: ''},
  // allureid: 45405953-4d67-4708-b5a8-f8d164057ef9
  {price: 100, min_price: 50, currency: 'USD', text: '50 USD', input: '50'},
]) {
  test('Ozon · минимум ' + limits.text, async ({page, browser, baseURL}) => {
    // Given
    await assignToggle(browser, baseURL!, flag, [2])
    const {calculator} = await openOzonCalculator(page)
    await page.route(ozonApi + 'ozon/prices/limits?**', route => route.fulfill({json: limits}))
    const posts: string[] = []
    let preview: unknown
    await page.route(ozonApi + 'ozon/prices/preview', route => {
      posts.push(route.request().url())
      preview = route.request().postDataJSON()
      return route.fulfill({status: 422, json: {}})
    })

    // When
    await calculator.getByText('Минимальная цена Ozon', {exact: true}).click()
    const input = calculator.getByRole('spinbutton', {name: 'Новый минимум, ₽'})
    await expect(input).toHaveValue(limits.input)

    // Then
    await expect(calculator.getByText('Минимум Ozon · ' + limits.text)).toBeVisible()
    if (limits.currency === 'RUB') {
      await input.fill('500')
      await calculator.getByText('Минимальная цена Ozon', {exact: true}).click()
      expect(posts).toEqual([])
    } else {
      await expect(input).toBeDisabled()
      await expect(calculator.getByText('Цена без акций · 100 USD')).toBeVisible()
      await calculator.getByRole('button', {name: 'Сохранить цену'}).click()
      await page.getByRole('button', {name: 'Проверить изменение цены'}).click()
      await expect.poll(() => posts.length).toBe(1)
      expect(preview).toMatchObject({new_min_price: null, minimum_only: false})
      await expect(page.getByRole('button', {name: 'Подтвердить отправку в Ozon'})).toHaveCount(0)
    }
  })
}

// allureid: 7a608997-c830-418f-ab09-170ec736775d
test('Ozon · подробности калькулятора не меняют геометрию истории и акций', async ({page, browser, baseURL}) => {
  // Given
  await assignToggle(browser, baseURL!, flag, [2])
  await page.setViewportSize({width: 390, height: 740})
  const {drawer, mode, calculator} = await openOzonCalculator(page)
  await page.route(ozonApi + 'ozon/promotions?**', route => route.fulfill({json: {
    checked_at: '2026-12-29T08:00:00Z', complete: true, items: [{
      action: {id: 3, title: 'Тестовая акция Ozon', date_start: '2026-12-20', date_end: '2026-12-29', freeze_date: null},
      status: 'candidate', product: {price: null, action_price: {amount: 730, currency: 'RUB'}, max_action_price: null, stock: 5, min_stock: 1},
    }],
  }}))
  await page.route(ozonApi + 'ozon/promotions/entry?**', route => route.fulfill({json: {items: []}}))
  const historyTab = drawer.getByRole('tab', {name: 'История'})
  const promotionsTab = drawer.getByRole('tab', {name: 'Акции'})
  const economicsTab = drawer.getByRole('tab', {name: 'Экономика'})
  const chart = drawer.getByRole('group', {name: 'Динамика товара за 14 дней'})
  const table = drawer.getByRole('table').filter({has: page.getByRole('columnheader', {name: 'Цена акции'})})
  const dimensions = (locator: Locator) => locator.evaluate(el => [el.clientWidth, el.clientHeight, el.scrollWidth])
  await historyTab.click()
  await expect(chart).toBeVisible()
  const before = await dimensions(chart)
  await chart.locator('.ue1c-chart-hit').nth(3).hover()
  await expect(drawer.locator('.ozon-chart-values')).toBeVisible()
  expect(await dimensions(chart)).toEqual(before)
  const historySize = await dimensions(chart)
  await promotionsTab.click()
  await expect(table).toBeVisible()
  const tableSize = await dimensions(table)

  // When
  await economicsTab.click()
  await mode.press('Space')
  await expect(mode).toBeChecked()

  // Then
  await historyTab.click()
  await expect(calculator).toBeHidden()
  expect(await dimensions(chart)).toEqual(historySize)
  await drawer.getByRole('button', {name: '7 дней', exact: true}).click()
  await expect(drawer.getByRole('group', {name: 'Динамика товара за 7 дней'})).toBeVisible()
  await promotionsTab.click()
  expect(await dimensions(table)).toEqual(tableSize)
  await expect(table).toContainText('730 ₽')
  await table.getByRole('button', {name: 'Тестовая акция Ozon'}).click()
  const price = drawer.getByRole('textbox', {name: 'Цена акции'})
  await expect(price).toHaveValue('730')
  await price.fill('715')
  await economicsTab.click()
  await expect(price).toHaveCount(0)
  await expect(chart).toBeHidden()
  const week = drawer.getByRole('group', {name: 'Динамика товара за 7 дней'})
  await expect(week).toBeVisible()
  await drawer.getByRole('button', {name: '14 дней', exact: true}).click()
  await expect(chart).toBeVisible()
  expect(await dimensions(chart)).toEqual(historySize)
  await expect(drawer.locator('.ozon-promotions')).toHaveCount(0)
})

// allureid: 53016557-14d3-461f-be38-09717a6a4b6a
test('Ozon · подтверждённый новый минимум перечитывается из ограничений и журнала', async ({page, browser, baseURL}) => {
  // Given
  await assignToggle(browser, baseURL!, flag, [2])
  const {calculator} = await openOzonCalculator(page)
  const now = Date.now()
  const initial = {
    id: 'X', state: 'prepared', updated_at: new Date(now).toISOString(), expires_at: new Date(now + 180000).toISOString(),
    plan: {price: 1000, previous_price: 1000, min_price: 550, previous_min_price: 500, old_price: 1400, currency: 'RUB', impacts: []},
  }
  const verifying = {...initial, state: 'verifying', sent_at: new Date(now + 1000).toISOString(), updated_at: new Date(now + 1000).toISOString()}
  const done = {...initial, state: 'succeeded', minimum_verified_at: new Date(now + 2000).toISOString(), updated_at: new Date(now + 2000).toISOString()}
  const posts: {action: string; body: unknown}[] = []
  let state: typeof initial | null = null
  let historyRead = 0
  let limitRead = 0
  await page.route(ozonApi + 'ozon/prices?**', route => {
    if (state?.state === 'verifying' && ++historyRead === 2) state = done
    return route.fulfill({json: {items: state ? [state] : [], price_change_in_progress: state?.state === 'verifying'}})
  })
  await page.route(ozonApi + 'ozon/prices/limits?**', route => {
    limitRead++
    return route.fulfill({json: {price: 1000, min_price: state?.state === 'succeeded' ? 550 : 500, currency: 'RUB'}})
  })
  await page.route(ozonApi + 'ozon/prices/preview', route => {
    posts.push({action: 'preview', body: route.request().postDataJSON()})
    state = initial
    return route.fulfill({json: state})
  })
  await page.route(ozonApi + 'ozon/prices/X/confirm?store=north', route => {
    posts.push({action: 'confirm', body: route.request().postDataJSON()})
    state = verifying
    return route.fulfill({json: state})
  })

  // When
  await calculator.getByText('Минимальная цена Ozon', {exact: true}).click()
  const minimum = calculator.getByRole('spinbutton', {name: 'Новый минимум, ₽'})
  await expect(minimum).toHaveValue('500')
  await minimum.fill('550')
  await calculator.getByRole('button', {name: 'Сохранить цену'}).click()
  const dialog = page.getByRole('dialog', {name: 'Изменение цены в Ozon'})
  await dialog.getByRole('button', {name: 'Проверить изменение цены'}).click()
  await expect(dialog.getByText('500 ₽ → 550 ₽')).toBeVisible()

  // Then
  expect(posts).toEqual([{action: 'preview', body: {
    store: 'north', article: 'SKU-01', target_field: 'base_price', target_price: '1000',
    new_min_price: '550', minimum_only: true,
  }}])
  await dialog.getByRole('button', {name: 'Подтвердить отправку в Ozon'}).click()
  await expect(dialog.getByText('Проверяем результат в Ozon', {exact: true})).toBeVisible()
  await expect(dialog.getByText('Минимум подтверждён · 550 ₽')).toBeVisible({timeout: 8000})
  expect(posts.slice(1)).toEqual([{action: 'confirm', body: {confirmed: true}}])
  await dialog.getByRole('button', {name: 'Закрыть изменение цены'}).click()
  await expect(calculator.getByText('Минимум Ozon · 550 RUB')).toBeVisible()
  await expect(minimum).toHaveValue('550')
  expect(limitRead).toBeGreaterThan(1)
  await calculator.getByText('Журнал изменения цен').click()
  await expect(calculator.getByText('Минимум подтверждён · 550 ₽')).toBeVisible()
})

// allureid: bb151b2b-502f-4378-bcec-6a8cb2183095
test('Ozon · карточка основного сайта использует шаблонные поля и стили', async ({page}) => {
  // Given
  await page.setViewportSize({width: 1366, height: 698})
  const fixture = storageApi()
  const row = {...fixture.product, ...ozonRows[0], store_slug: 'test-ozon',
    current_economics: fixture.product.current_economics}
  const base = legacy + '/api/unit-economics-1c/'
  await page.route(base + 'ozon?**', route => {
    const url = new URL(route.request().url())
    return route.fulfill({json: url.searchParams.has('article') ? {ok: true, product: row} : {
      ok: true, products: [row], period_from: '2026-12-14', period_to: '2026-12-20', last_complete_day: '2026-12-20',
    }})
  })
  await page.route(base + 'product-comments/OZON**', route => route.fulfill({json: {comments: []}}))
  await page.route(base + 'ozon/history**', async route => route.fulfill({
    json: {ok: true, ...await (await fixture.fetch(route.request().url())).json()},
  }))
  await page.route(base + 'ozon/reports/target-price?**', route => route.fulfill({json: {ok: true, rows: []}}))
  await startSession(page, legacy, 'a')

  // When
  await page.goto(legacy + ozonPath + '?ui=legacy')
  await page.locator('tbody .ue1c-product-name').first().press('Enter')

  // Then
  await expect(page).toHaveURL(legacy + ozonPath + '?ui=legacy')
  const drawer = page.locator('#ue1c-detail.is-open')
  const seller = drawer.getByRole('spinbutton', {name: 'Цена с акцией', exact: true})
  await expect(seller).toHaveValue('1000')
  await expect(drawer.getByRole('heading', {name: 'Расчёт чистой прибыли'})).toBeVisible()
  await expect(drawer.locator('#ue1c-price-metrics')).toBeVisible()
  const chart = drawer.getByRole('group', {name: /Динамика по дням/})
  await chart.scrollIntoViewIfNeeded()
  await expect(chart).toBeInViewport()
  await expect(drawer.getByRole('button', {name: 'Сохранить цену'})).toBeVisible()
  expect(await drawer.getByRole('group', {name: 'Цены и скидки'}).evaluate(el => getComputedStyle(el).display)).toBe('contents')
  expect(await drawer.locator('.ozon-profit .ue1c-calculator-body').evaluate(el => getComputedStyle(el).display)).toBe('grid')
  expect(await drawer.locator('.ue1c-drawer-body').evaluate(el => getComputedStyle(el).overflowY)).toBe('auto')
  const styles = await page.evaluate(() => Array.from(document.styleSheets, sheet => sheet.href ?? ''))
  expect(styles.some(url => url.includes('/static/economics/shared/dashboard.css'))).toBe(true)
  expect(styles.some(url => /CalculatorLayout-.*\.css|\/unit-economics\/calculator\.css/.test(url))).toBe(false)
})

async function expectShimmersToFillTable(wrap: Locator) {
  await expect.poll(() => wrap.evaluate(element => element.clientHeight)).toBeGreaterThan(250)
  await expect.poll(() => wrap.evaluate(element => {
    const body = element.querySelector('tbody')!
    const viewBottom = element.getBoundingClientRect().top + element.clientTop + element.clientHeight
    return Math.max(0, viewBottom - body.getBoundingClientRect().bottom)
  })).toBeLessThanOrEqual(1)
}

// allureid: cbd932d7-0adb-432a-8b40-cc77cef772dd
test('ЯМ показывает доступную таблицу с временными строками при разных размерах окна', async ({page}) => {
  // Given
  await mockTable(page)
  let release!: () => void
  let releaseModule!: () => void
  const gate = new Promise<void>(resolve => { release = resolve })
  const moduleGate = new Promise<void>(resolve => { releaseModule = resolve })
  await page.route('**/src/yandex-economics/YandexEconomics.tsx*', async route => {
    await moduleGate
    await route.continue()
  })
  await page.route(turnoverApi + '**', async route => {
    await gate
    await route.fulfill({json:turnoverJson(products.slice(0,21),new URL(route.request().url()).searchParams)})
  })
  const addressReads: string[] = []
  page.on('request', request => {
    if (new URL(request.url()).searchParams.has('article')) addressReads.push(request.url())
  })

  // When
  await page.setViewportSize(viewport(1440))
  await page.goto(path, {waitUntil:'domcontentloaded'})
  const table = page.getByRole('table',{name:'Товары Яндекс Маркета'})
  const wrap = page.getByRole('region',{name:'Прокрутка таблицы товаров'})
  const shimmer = table.locator('tbody td .economics-skeleton').first()

  // Then
  await expect(shimmer).toBeVisible()
  const search = page.locator('.economics-toolbar input[type="search"]')
  await expect(search).toBeVisible()
  await expectShimmersToFillTable(wrap)
  const tableTop = () => wrap.evaluate(element => element.getBoundingClientRect().top)
  const loadingTop = await tableTop()
  releaseModule()
  await expect(page.getByRole('searchbox')).toBeEditable()
  await expectShimmersToFillTable(wrap)
  await expect.poll(tableTop).toBeCloseTo(loadingTop, 0)
  await expect(table.getByRole('columnheader',{name:'ТО, ₽',exact:true})).toBeVisible()
  await expect(table).toContainText('Итого · 0')
  await expect(page.getByRole('button',{name:'Следующая страница'})).toBeDisabled()
  await expect(table.getByRole('button',{name:'Фильтр · ТО, ₽'})).toBeDisabled()
  await expect(table.locator('tbody button')).toHaveCount(0)
  await expect(page.locator('.ui-route-skeleton, .ue1c-load-state')).toHaveCount(0)
  await page.getByRole('button',{name:'Колонки',exact:true}).click()
  await page.getByRole('button',{name:'Показатели · Реклама за период'}).click()
  await page.getByRole('checkbox',{name:'CTR, %',exact:true}).uncheck()
  await page.getByRole('button',{name:'Колонки',exact:true}).click()

  // When
  const wideRows = await table.locator('tbody tr').count()
  await page.setViewportSize({width:1440,height:600})
  await expect.poll(() => table.locator('tbody tr').count()).toBeLessThan(wideRows)
  await expectShimmersToFillTable(wrap)
  await page.setViewportSize(mobile)
  await wrap.focus()
  await wrap.press('ArrowRight')

  // Then
  await expect(wrap).toBeFocused()
  await expect.poll(() => wrap.evaluate(element => element.scrollLeft)).toBeGreaterThan(0)
  await expect(shimmer).toBeVisible()
  await expectShimmersToFillTable(wrap)
  await expect(table.getByRole('columnheader',{name:'CTR, %',exact:true})).toHaveCount(0)
  expect(addressReads).toEqual([])

  // When
  release()

  // Then
  await expect(table).toContainText('Итого · 21')
  await expect(table.getByRole('columnheader',{name:'CTR, %',exact:true})).toHaveCount(0)
  await page.getByRole('button',{name:'Следующая страница'}).click()
  await expect(table.locator('tbody .ue1c-product-name')).toHaveCount(1)
  expect(addressReads).toEqual([])
})

// allureid: 47b54635-54f5-47f5-a5bf-918d2b108b00
test('Ozon сохраняет клеточные шиммеры без анимации при уменьшенном движении', async ({page,browser,baseURL}) => {
  // Given
  await assignToggle(browser,baseURL!,flag,[2])
  await mockOzon(page)
  let releaseProducts!: () => void, releaseComments!: () => void
  let releaseContext!: () => void
  const productsGate = new Promise<void>(resolve => { releaseProducts = resolve })
  const commentsGate = new Promise<void>(resolve => { releaseComments = resolve })
  const contextGate = new Promise<void>(resolve => { releaseContext = resolve })
  await page.route(contextPath, async route => {
    await contextGate
    await route.fallback()
  })
  for (const resource of ['catalog','metrics']) {
    await page.route(ozonApi + 'ozon/' + resource + '**', async route => {
      await productsGate
      await route.fulfill({json:{products:ozonRows.slice(0,1)}})
    })
  }
  await page.route(comments,async route => {
    await commentsGate
    await route.fulfill({json:{comments:[]}})
  })

  // When
  await page.setViewportSize(viewport(1440))
  await page.emulateMedia({reducedMotion:'no-preference'})
  const contextRequest = page.waitForRequest(request => request.url() === contextPath)
  await page.goto(ozonPath)
  await contextRequest

  // Then
  const table = page.getByRole('table',{name:'Товары Ozon'})
  const wrap = page.getByRole('region',{name:'Прокрутка таблицы товаров'})
  const indicator = table.locator('tbody td .economics-skeleton i').first()
  await expect(indicator).toHaveCSS('animation-name','economics-skeleton')
  const search = page.locator('.economics-toolbar input[type="search"]')
  await expect(search).toBeVisible()
  await expectShimmersToFillTable(wrap)
  const tableTop = () => wrap.evaluate(element => element.getBoundingClientRect().top)
  const loadingTop = await tableTop()
  releaseContext()
  await expect(page.getByRole('searchbox')).toBeEditable()
  await expectShimmersToFillTable(wrap)
  await expect.poll(tableTop).toBeCloseTo(loadingTop, 0)
  await expect(table.getByRole('columnheader',{name:'Комментарии',exact:true})).toBeVisible()
  await expect(table.locator('tbody button')).toHaveCount(0)
  await expect(table).toContainText('Итого · 0')

  // When
  await page.setViewportSize(mobile)
  await page.emulateMedia({reducedMotion:'reduce'})
  await wrap.focus()
  await wrap.press('ArrowRight')

  // Then
  await expect.poll(() => wrap.evaluate(element => element.scrollLeft)).toBeGreaterThan(0)
  await expect(indicator).toBeVisible()
  await expect(indicator).toHaveCSS('animation-name','none')
  await expectShimmersToFillTable(wrap)
  await expect(page.getByRole('button',{name:'Колонки',exact:true})).toBeVisible()
  await expect(page.getByRole('button',{name:'Следующая страница'})).toBeDisabled()

  // When
  releaseProducts()

  // Then
  await expect(table).toContainText('Итого · 1')
  await expect(table.locator('tbody .ue1c-col-comments .economics-skeleton i')).toHaveCSS('animation-name','none')
  releaseComments()
  await expect(table.locator('tbody .economics-skeleton')).toHaveCount(0)
  await expect(table.getByRole('button',{name:title})).toBeVisible()
})

// allureid: bc635d7e-d878-4977-90da-c0bb49e37edc
test('общая геометрия таблиц на четырёх ширинах', async ({page, browser, baseURL}) => {
  // Given
  await assignToggle(browser, baseURL!, flag, [2])
  await openTable(page)
  test.setTimeout(240000)
  const sizes = new Map<number, number[]>()
  for (const marketplace of ['ЯМ', 'Ozon']) {
    // When
    if (marketplace === 'Ozon') {
      await mockOzon(page)
      await page.route(ozonApi + 'ozon?**', route => route.fulfill({status:500,json:{}}))
      await page.route(ozonApi + 'ozon/metrics**', route => route.fulfill({ json: {
        products: ozonRows.map((row,i) => ({...row, economics_7d: {...row.economics_7d, turnover:12345678.9 - i}})),
      }}))
    }
    for (const width of [390,1440,1920,2560]) {
      await page.setViewportSize(viewport(width))
      if (marketplace === 'Ozon') {
        await page.goto(ozonPath)
        await expect(page.getByText('Итого · 101')).toBeVisible()
      }
      await page.evaluate(() => document.fonts.ready)
      // Then
      const dimensions = await page.evaluate(() => [
        'thead tr','thead tr:nth-child(2)','thead tr:last-child','tbody tr','.ue1c-product-thumb','.ue1c-table-footer',
        '.economics-column-sort','.tf-btn','.ue1c-comment-input','.ue1c-search-field input','.ue1c-column-settings button',
      ].map(s => Math.round(document.querySelector(s)!.getBoundingClientRect().height)))
      console.log(marketplace, width, dimensions)
      await captureGrid(page, marketplace + width)
      expect.soft(await page.locator('.ue1c-table-card').getAttribute('class')).toContain('economics-table')
      if (marketplace === 'ЯМ') sizes.set(width, dimensions)
      else for (const i of [0,1,2,4,5,6,7,8,9,10]) expect.soft(dimensions[i]).toBe(sizes.get(width)![i])
      const wrap = page.locator('.ue1c-table-wrap')
      if (width === 390) expect.soft((await page.locator('tbody td').first().boundingBox())!.width).toBeLessThanOrEqual(196)
      const sort = page.getByLabel('Сортировка · Товар',{exact:true})
      await sort.press('Tab')
      await expect(page.getByRole('button',{name:'Фильтр · Товар',exact:true})).toBeFocused()
      await expect(page.locator(':focus-visible')).not.toHaveCSS('outline-style','none')
      await expect(page.locator('.ue1c-search-field svg')).toBeVisible()
      await expect(page.locator('.ue1c-column-settings button svg')).toBeVisible()
      await page.getByLabel('Колонки',{exact:true}).click()
      await expect(page.getByLabel('Масштаб таблицы в процентах')).toBeVisible()
      await page.getByLabel('Колонки',{exact:true}).click()
      for (const button of await page.locator('thead .tf-btn').all()) {
        await button.focus()
        await button.press('Enter')
        const menu = page.locator('.tf-popover:popover-open')
        await expect(menu.locator('.tf-sort-btn').first()).toBeVisible()
        await expect(menu.getByRole('searchbox')).toBeVisible()
        await expect(menu.getByRole('checkbox').first()).toBeVisible()
        await expect(menu.getByText(/Выбрать все/)).toBeVisible()
        await expect(menu.getByText('Сбросить',{exact:true})).toBeVisible()
        await expect(menu.getByText('OK')).toBeVisible()
        await menu.getByText('Отмена').click()
      }
      await expect(page.locator('thead .column-search')).toHaveCount(0)
      await wrap.evaluate(el => el.scrollTo(0,0))
      await page.screenshot({path:test.info().outputPath(marketplace + width + '.png')})
      await page.locator('tbody .ue1c-product-name').first().press('Tab')
      await expect(page.getByRole('button',{name:/Скопировать/}).first()).toBeFocused()
      await page.getByLabel('Товаров на странице').press('Tab')
      await expect(page.locator('.ue1c-pagination :focus-visible')).toBeVisible()
      for (const fraction of [.5,1,0]) {
        const offsets = await wrap.evaluate((box, f) => {
          box.scrollTo((box.scrollWidth - box.clientWidth) * f, (box.scrollHeight - box.clientHeight) * f)
          const rect = box.getBoundingClientRect()
          return [box.querySelector('thead')!.getBoundingClientRect().top - rect.top,
            box.querySelector('td')!.getBoundingClientRect().left - rect.left]
        }, fraction)
        for (const offset of offsets) expect.soft(Math.abs(offset)).toBeLessThan(3)
      }
    }
    const ozon = marketplace === 'Ozon'
    await page.evaluate(([key,settings])=>localStorage.setItem(key,settings),[ozon?ozonKey:yandexKey,JSON.stringify({
      hidden:['newness','actual','stock','advertising'],
      details:{current:{hidden:ozon?['26','3']:['current:1']},tag:{hidden:ozon?['11','12','13','14','16','17']:
        ['tag:0','tag:1','tag:2','tag:3','tag:5','tag:6']}},
    })])
    const sample = ozonRows.map(row=>({...row,name:'А'.repeat(300),tag_data:{code:'U'},current_economics:{margin:3195.70}}))
    await page.route(ozon?ozonApi+'ozon/catalog**':catalogApi,route=>route.fulfill({json:{ok:true,products:sample}}))
    await page.route(ozon?ozonApi+'ozon/metrics**':api+'/calculations**',route=>
      new URL(route.request().url()).searchParams.has('article') ? route.fallback() :
        route.fulfill({json:{ok:true,calculations:sample,products:sample,period_days:7}}))
    await page.reload()
    await expect(page.locator('.ue1c-code-pill').first()).toHaveText('U')
    await expect(page.locator('col')).toHaveCount(4)
    for (const width of [390,1440,1920,2560]) {
      await page.setViewportSize(viewport(width))
      await captureGrid(page, marketplace + '-compact-' + width)
      console.log(marketplace,width,await grid(page))
    }
  }
})

// allureid: bfd742fb-5756-452b-8ae9-e13bca52e6f2
test('Ozon сохраняет прямой выбор страниц и размеры выдачи', async ({page,browser,baseURL}) => {
  // Given
  await assignToggle(browser, baseURL!, flag, [2])
  await mockOzon(page)
  await page.goto(ozonPath)
  const nav = page.getByRole('navigation', {name:'Страницы'})
  // When
  await nav.getByText('6').click()
  await nav.getByText('5').click()
  // Then
  for (const number of ['1','4','5','6']) await expect(nav.getByText(number)).toBeVisible()
  for (const [size,last] of [['20','6'],['50','3'],['100','2']]) {
    await page.getByLabel('Товаров на странице').selectOption(size)
    await nav.getByText(last).click()
    await expect(page.locator('tbody tr')).toHaveCount(1)
    await expect(page.locator('tbody')).toContainText('Фонарь 101')
    await expect(nav.getByLabel('Следующая страница')).toBeDisabled()
  }
})

// allureid: 0e623000-7bab-439e-8576-7d6be07d69b2
test('Ozon сохраняет 480 символов один раз при уходе из поля', async ({page,browser,baseURL}) => {
  // Given
  await assignToggle(browser, baseURL!, flag, [2])
  await mockOzon(page)
  const writes: unknown[] = []
  let release!: () => void
  const saved = new Promise<void>(resolve => { release = resolve })
  await page.route(comments, async route => {
    if (route.request().method() !== 'PUT') return route.fallback()
    const json = route.request().postDataJSON()
    writes.push(json)
    await saved
    await route.fulfill({json})
  })
  await page.goto(ozonPath)
  const field = page.locator('tbody textarea').first()
  // When
  await field.fill('А'.repeat(481))
  expect(writes).toEqual([])
  await field.blur()
  await expect(field).toBeDisabled()
  await field.dispatchEvent('focusout')
  release()
  // Then
  await expect(field).toBeEnabled()
  await expect(field).toHaveValue('А'.repeat(480))
  expect(writes).toEqual([{store_slug:'north',article:'SKU-01',text:'А'.repeat(480)}])
  await expect(page.locator('tbody textarea').nth(1)).toHaveValue('')
})

const ozonKey = 'checkstock.unit-economics-ozon.columns.2'
const yandexKey = 'checkstock.unit-economics-yandex.columns.2'

// allureid: 1b294d8b-0eee-485d-908b-07ec72625c48
test('Ozon объединяет верхний поиск и точный выбор значений', async ({page,browser,baseURL}) => {
  // Given
  await assignToggle(browser,baseURL!,flag,[2])
  await mockOzon(page)
  await page.route(ozonApi + 'ozon/table-events**',route => route.fulfill({status:204}))
  await page.route(ozonApi + 'ozon/table-version**',route => route.fulfill({json:{}}))
  const version = page.waitForRequest(ozonApi + 'ozon/table-version**')
  const rows = ozonRows.slice(0,3).map((row,i) => ({...row,name:['Лампа А','Лампа Б','Стол'][i],
    economics_7d:{turnover:[10,100,50][i]}}))
  await page.route(ozonApi + 'ozon/metrics**', route => route.fulfill({json:{products:rows}}))
  await page.route(comments, route => route.fulfill({json:{comments:rows.map((row,i) => ({
    ...row, text:i === 1 ? 'План Б' : 'План',
  }))}}))
  await page.goto(ozonPath)
  const names = page.locator('tbody .ue1c-product-name')
  await expect(names).toHaveText(['Лампа Б','Стол','Лампа А'])
  expect(new URL((await version).url()).searchParams.get('view')).toBe('metrics')
  const requests: string[] = []
  page.on('request', request => {
    const url = new URL(request.url())
    if (url.href.startsWith(ozonApi) && !/\/table-(events|version)$/.test(url.pathname)) requests.push(request.url())
  })
  // When
  await searchBox(page).fill('АМП')
  await expect(names).toHaveText(['Лампа Б','Лампа А'])
  await choose(page,'Комментарии','План')
  await expect(names).toHaveText(['Лампа А'])
  await choose(page,'Комментарии')
  const menu = await openFilter(page,'ТО, ₽')
  await menu.getByRole('searchbox').fill('10')
  await expect(menu.locator('.tf-value-item span')).toHaveText(['10','100'])
  await expect(names).toHaveText(['Лампа Б','Лампа А'])
  await menu.getByText('Сбросить',{exact:true}).click()
  await menu.getByLabel('10',{exact:true}).check()
  await menu.getByText('OK').click()
  // Then
  await expect(names).toHaveText(['Лампа А'])
  await expect(turnover(page)).toHaveText('10')
  await choose(page,'ТО, ₽')
  await searchBox(page).clear()
  await page.getByLabel('Сортировка · Товар').press('Enter')
  await expect(names).toHaveText(['Лампа А','Лампа Б','Стол'])
  await (await openFilter(page,'Товар')).getByText('Сбросить сортировку').click()
  await expect(names).toHaveText(['Лампа Б','Стол','Лампа А'])
  expect(requests).toEqual([])
})

// allureid: b25865e5-a5db-4c1e-80d9-f5a1b658a0f9
test('Ozon сохраняет прежние ширины без применения', async ({page,browser,baseURL}) => {
  // Given
  await assignToggle(browser,baseURL!,flag,[2])
  await mockOzon(page)
  const legacy = {0:310,1:230,4:120,26:95}
  const widths = () => page.locator('col').evaluateAll(cols => cols.map(col => col.getBoundingClientRect().width))
  const samples = []
  for (const saved of [undefined,legacy]) {
    await page.evaluate(([key,data]) => localStorage.setItem(key,data),
      [ozonKey,JSON.stringify({order:['current','actual'],hidden:['tag'],widths:saved})])
    await page.goto(ozonPath)
    await expect(page.getByText('Итого · 101')).toBeVisible()
    await expect(page.locator('.ue1c-group-row th').nth(1)).toHaveAttribute('data-column-group','current')
    await expect(page.locator('col[data-column-group=tag]')).toHaveCount(0)
    const before = await widths()
    // When
    await settings(page).click()
    await option(page,'Реклама').getByLabel('Выше').click()
    await page.getByRole('checkbox',{name:'Тег',exact:true}).check()
    await settings(page).click()
    await choosePeriod(page, '14')
    await page.reload()
    // Then
    await expect(page.getByText('Реклама за 14 дней')).toBeVisible()
    await expect(page.getByText('Экономика за 14 дней')).toBeVisible()
    await expect(page.locator('col[data-column-group=tag]')).toHaveCount(7)
    samples.push([before,await widths()])
  }
  expect(samples[1]).toEqual(samples[0])
  expect(await page.evaluate(key => JSON.parse(localStorage.getItem(key)!).widths,ozonKey)).toEqual(legacy)
})

const settings = (page:Page) => page.getByRole('button',{name:'Колонки',exact:true})
const option = (page:Page,name:string) => page.locator('.ue1c-column-option').filter({has:page.getByRole('checkbox',{name,exact:true})})
const searchBox = (page:Page) => page.getByRole('searchbox',{name:'Поиск по всем столбцам таблицы'})
const turnover = (page:Page) => page.locator('.ue1c-totals-row [data-column-group=actual]').first()

async function openFilter(page:Page,label:string) {
  await page.getByRole('button',{name:'Фильтр · ' + label,exact:true}).first().click()
  return page.locator('.tf-popover:popover-open')
}

async function choose(page:Page,label:string,...values:string[]) {
  const menu = await openFilter(page,label)
  await menu.getByText(values.length ? /^Сбросить$/ : /Выбрать все/).click()
  for (const value of values) await menu.getByRole('checkbox',{name:value,exact:true}).check()
  await menu.getByText('OK').click()
}

// allureid: 6fdb4e59-3685-4684-ad83-0cbe78717122
test('переходы между площадками изолируют настройки и фильтры', async ({page,browser,baseURL}) => {
  // Given
  await assignToggle(browser,baseURL!,flag,[2])
  await mockTable(page)
  await mockOzon(page)
  await page.route(contextPath,route => route.fulfill({json:{
    ok:true, economics_preview:true,stores:['north','south'].map(slug => ({slug,name:slug,marketplaces:['OZON','YANDEX MARKET']})),
  }}))
  await page.evaluate(([ym,oz]) => {
    localStorage.setItem(ym,JSON.stringify({scale:120}))
    localStorage.setItem(oz,JSON.stringify({hidden:['tag']}))
  },[yandexKey,ozonKey])
  const navigate = async (name:string) => {
    await page.getByRole('button',{name:'Юнит-экономика 1С',exact:true}).click()
    await page.getByRole('link',{name,exact:true}).click()
    await expect(page.getByText('Итого · 101')).toBeVisible()
  }
  await page.route(ozonApi + 'ozon?**',route => route.fulfill({status:500,json:{}}))
  await page.goto(path)
  await page.getByLabel('Магазин',{exact:true}).selectOption('north')
  await expect(page.getByText('Итого · 100',{exact:true})).toBeVisible()
  const ymFilter = await openFilter(page,'ТО, ₽')
  await ymFilter.getByRole('checkbox').first().uncheck()
  await ymFilter.getByText('OK').click()
  await expect(page.getByText('Итого · 99',{exact:true})).toBeVisible()
  const ymComments = page.locator('col[data-column-group=comments]')
  const ymCommentWidth = await ymComments.evaluate(column => getComputedStyle(column).width)
  // When
  await navigate('Ozon')
  const ozComments = page.locator('col[data-column-group=comments]')
  await expect(ozComments).toHaveCSS('width','118px')
  await page.getByLabel('Изменить ширину · Комментарии').press('ArrowRight')
  await settings(page).click()
  await option(page,'Реклама').getByLabel('Выше').click()
  await scaleTo(page,'таблицы',150)
  await settings(page).click()
  await searchBox(page).fill('Фонарь 2')
  await choose(page,'Товар','Фонарь 2')
  await page.locator('tbody .ue1c-product-name').first().click()
  await page.locator('.ozon-drawer .ue1c-close').click()
  await navigate('Яндекс Маркет')
  // Then
  const header = page.locator('.ue1c-subhead-row th').first()
  await expect(header).toHaveCSS('font-size','14.4px')
  await expect(ymComments).toHaveCSS('width',ymCommentWidth)
  await expect(page.locator('col[data-column-group=tag]')).toHaveCount(7)
  await navigate('Ozon')
  await expect(header).toHaveCSS('font-size','12px')
  await expect(page.locator('col[data-column-group=tag]')).toHaveCount(0)
  await page.reload()
  await expect(searchBox(page)).toHaveValue('')
  await expect(ozComments).toHaveCSS('width','128px')
  await settings(page).click()
  await expect(page.getByLabel('Масштаб таблицы в процентах')).toHaveValue('150')
  const order = await page.evaluate(key => JSON.parse(localStorage.getItem(key)!).order as string[],ozonKey)
  expect(order.indexOf('advertising')).toBeLessThan(order.indexOf('tag'))
})

// allureid: 6360073a-2712-4c83-93ba-ce74be4b6b40
test('Ozon открывает карточки по магазину и копирует только существующие значения', async ({page,browser,baseURL,context}) => {
  // Given
  await assignToggle(browser,baseURL!,flag,[2])
  await context.grantPermissions(['clipboard-read','clipboard-write'])
  await mockOzon(page)
  await page.route(ozonApi + 'ozon/metrics**', route => route.fulfill({json:{products:[
    {...ozonRows[0],barcode:'1234567890123',reviews_count:17,data_issues:[{detail:'Нет закупки'}]},ozonRows[1],
  ]}}))
  await page.route(ozonApi + 'ozon?**',route => route.fulfill({status:500,json:{}}))
  await page.goto(ozonPath)
  const rows = page.locator('tbody tr')
  const north = rows.first(), south = rows.nth(1)
  await expect(north.locator('.ue1c-product-name')).toHaveAttribute('title','Нет закупки')
  await expect(north).toContainText('4 дн.')
  await expect(south).toContainText('нет данных')
  await expect(south.getByLabel(/Скопировать баркод/)).toHaveCount(0)
  // When
  for (const value of ['SKU-01','1234567890123']) {
    await north.getByRole('button',{name:new RegExp('Скопировать .*' + value)}).locator('svg').click()
    await expect.poll(() => page.evaluate(() => navigator.clipboard.readText())).toBe(value)
  }
  // Then
  for (const [row,slug] of [[south,'south'],[north,'north']] as const) {
    const request = page.waitForRequest(req => req.url().includes(ozonApi + 'ozon?'))
    await row.locator('.ue1c-product-name').press('Enter')
    const params = new URL((await request).url()).searchParams
    expect(params.get('store')).toBe(slug)
    expect(params.get('article')).toBe('SKU-01')
    await expect(page.locator('tr.is-selected')).toHaveCount(1)
    await expect(page.locator('tr.is-selected')).toContainText(slug)
    await page.locator('.ozon-drawer .ue1c-close').click()
  }
})


// allureid: 4ec43bdf-eeb9-4c46-9867-26f0eb8c945e
test('Ozon сохраняет смещения и страницу при публикации нового отчёта', async ({page,browser,baseURL}) => {
  // Given
  await assignToggle(browser,baseURL!,flag,[2])
  await mockOzon(page)
  await page.setViewportSize(viewport(1120))
  let version = 1
  const publication = () => ({version:String(version),published_at:'2026-10-0' + version + 'T10:00:00Z'})
  let release!: () => void
  const delay = new Promise<void>(resolve => { release = resolve })
  // Удерживаем ответ первого опроса до публикации, чтобы не потерять событие во время текущего GET.
  let publish!: () => void
  const published = new Promise<void>(resolve => { publish = resolve })
  await page.route(ozonApi + 'ozon/table-version**',async route => {
    await published
    await route.fulfill({json:publication()})
  })
  await page.route(ozonApi + 'ozon/table-events**',route => route.fulfill({status:204}))
  await page.route(ozonApi + 'ozon/metrics**',async route => {
    if (version === 2) await delay
    const rows = ozonRows.filter(p => p.store_slug === 'north').slice(0,version === 3 ? 23 : 65)
    await route.fulfill({json:{publication:publication(),products:[...rows,ozonRows[66]].map((p,i) => ({
      ...p, economics_7d:{turnover:100 * version - i},
    }))}})
  })
  await page.route(comments, route => route.fulfill({json:{comments:ozonRows.map(row => ({...row,text:row.article === 'SKU-67' ? 'План Б' : 'План'}))}}))
  await page.goto(ozonPath)
  await expect(page.getByText('Итого · 66')).toBeVisible()
  await page.getByLabel('Магазин',{exact:true}).selectOption('north')
  await choose(page,'Комментарии','План')
  await expect(page.getByText('Итого · 65')).toBeVisible()
  const next = page.getByLabel('Следующая страница')
  await next.click()
  await next.click()
  const wrap = page.locator('.ue1c-table-wrap')
  await wrap.evaluate(el => el.scrollTo(420,100))
  expect(await wrap.evaluate(el => [el.scrollLeft,el.scrollTop])).toEqual([420,100])
  const value = page.locator('tbody td[data-value-column="4"]').first()
  await expect(value).toHaveText('60')
  // When
  version = 2
  const requested = page.waitForRequest(ozonApi + 'ozon/metrics**')
  publish()
  expect(await (await requested).headerValue('x-ozon-report-version')).toBe('2')
  await expect(value).toHaveText('60')
  release()
  // Then
  await expect(value).toHaveText('160')
  expect(await wrap.evaluate(el => [el.scrollLeft,el.scrollTop])).toEqual([420,100])
  await expect(page.locator('.ue1c-pagination [aria-current]')).toHaveText('3')
  await expect(page.getByLabel('Магазин',{exact:true})).toHaveValue('north')
  version = 3
  await page.evaluate(() => window.dispatchEvent(new Event('online')))
  await expect(page.getByText('Показано 21–23 из 23')).toBeVisible()
  await expect(page.locator('.ue1c-pagination [aria-current]')).toHaveText('2')
  await expect(page.locator('.ue1c-totals-row [data-column-group=actual]').first()).toHaveText('6 647')
})

// allureid: 6b1fdc2b-cc4d-4bb7-ab97-d2812592496e
test('ЯМ возвращается с четвёртой страницы при сокращении выборки магазина', async ({page}) => {
  // Given
  await mockTable(page)
  const calculations = products.slice(0,61).map((p,i) => ({...p,article:'SKU' + i,store_slug:i<3?'north':'south'}))
  await mockTurnover(page, calculations)
  await page.route(api + '/calculations**',route => route.fulfill({json:{ok:true,period_days:7,calculations}}))
  await page.goto(path)
  await expect(page.getByText('Итого · 61')).toBeVisible()
  const next = page.getByLabel('Следующая страница')
  for (let i=0;i<3;i++) await next.click()
  await expect(page.getByText('Показано 61–61 из 61')).toBeVisible()
  // When
  const store = page.getByLabel('Магазин',{exact:true})
  await store.selectOption('north')
  // Then
  await expect(page.getByText('Итого · 3',{exact:true})).toBeVisible()
  await expect(page.locator('tbody tr')).toHaveCount(3)
  await expect(next).toBeDisabled()
  await expect(page.getByLabel('Предыдущая страница')).toBeDisabled()
  await store.selectOption('')
  await expect(next).toBeEnabled()
  await expect(page.getByText('Показано 1–20 из 61')).toBeVisible()
})

// allureid: 2140fc79-0cfa-442c-8ce6-cb74ba8dd6ee
test('ЯМ хранит два масштаба независимо от ширины комментария', async ({page}) => {
  // Given
  await openTable(page)
  const comments = page.getByRole('columnheader',{name:'Комментарии'})
  const handle = comments.getByRole('button',{name:/Изменить ширину/})
  const width = async () => (await comments.boundingBox())!.width
  const base = await width()
  const photo = page.locator('.ue1c-product-thumb').first()
  const initial = (await photo.boundingBox())!.height
  // When
  await handle.press('ArrowLeft')
  expect(await width()).toBe(base)
  await handle.press('ArrowRight')
  expect(await width()).toBe(base + 10)
  await page.getByLabel('Колонки',{exact:true}).click()
  for (const [label,scale] of [['шапки','120'],['таблицы','150']]) {
    const input = page.getByLabel('Масштаб ' + label + ' в процентах')
    await input.fill(scale)
    await input.press('Enter')
    expect(await width()).toBeCloseTo(base * 1.2 + 10,1)
  }
  await page.reload()
  // Then
  await expect(comments).toHaveCSS('font-size','14.4px')
  await expect.poll(width).toBeCloseTo(base * 1.2 + 10,1)
  const cookie = (await page.context().cookies()).find(({name}) => name === yandexKey + '.comment-width')
  expect(cookie?.expires).toBeGreaterThan(Date.now() / 1000)
  await expect(photo).toBeVisible()
  expect((await photo.boundingBox())!.height).toBeCloseTo(initial * 1.5,1)
})

// allureid: 31f07f5d-09bf-4118-a1d8-be692e393d26
test('ЯМ оставляет один вложенный ROI и восстанавливает скрытую группу', async ({page}) => {
  // Given
  await mockTable(page)
  await mockTurnover(page, products.slice(0,1))
  await page.route(api + '/calculations**',route => route.fulfill({json:{ok:true,
    period_days:Number(new URL(route.request().url()).searchParams.get('period_days')),
    calculations:[{...products[0],current_economics:{roi:3},economics_7d:{roi:12}}]}}))
  await page.goto(path)
  const panel = page.getByRole('button',{name:'Колонки',exact:true})
  await panel.click()
  const group = page.getByRole('button',{name:'Показатели · Экономика за период'})
  await group.locator('..').locator('..').getByLabel('Выше').click()
  await group.click()
  await page.getByLabel('Выше · ROI, %').click()
  // When
  for (const label of ['ТО, ₽','Маржа, ₽','Доставлено, шт.'])
    await page.getByRole('checkbox',{name:label,exact:true}).uncheck()
  await panel.click()
  await choosePeriod(page, '14')
  // Then
  const heading = page.locator('.ue1c-group-row [data-column-group=actual]')
  await expect(heading).toHaveText('Экономика за 14 дней')
  await expect(heading).toHaveAttribute('colspan','1')
  await expect(page.locator('tbody [data-column-group=actual]')).toHaveText('12%')
  await expect(page.locator('tbody [data-column-group=current]').last()).toHaveText('3%')
  const positions = await page.locator('th[data-column-group=actual], td[data-column-group=actual]')
    .evaluateAll(cells => cells.map(el => el.getBoundingClientRect().left))
  expect(new Set(positions).size).toBe(1)
  await panel.click()
  if (await group.getAttribute('aria-expanded') === 'false') await group.click()
  await page.getByRole('checkbox',{name:'ROI, %'}).uncheck()
  await expect(heading).toHaveCount(0)
  await page.getByRole('checkbox',{name:'Экономика за период'}).check()
  await expect(heading).toHaveAttribute('colspan','4')
})

// allureid: 1b4929f2-32dd-4eaf-8ad0-b6d1e2cdd65d
test('ЯМ переводит фокус в загруженный комментарий по Tab без записи', async ({page}) => {
  // Given
  const writes: string[] = []
  page.on('request',req => { if (req.method() !== 'GET') writes.push(req.url()) })
  await openTable(page)
  const field = page.locator('textarea').first()
  // When
  await page.locator('tbody tr').first().getByLabel(/Скопировать баркод/).press('Tab')
  // Then
  await expect(field).toBeEnabled()
  await expect(field).toHaveAccessibleName('Комментарий к товару ' + title)
  await expect(field).toBeFocused()
  expect(writes).toEqual([])
})


// allureid: 63d5f15a-2818-426a-95b9-19897636038e
test('ЯМ сортирует числа с пропусками и очищает фильтр скрытой метрики', async ({page}) => {
  // Given
  await mockTable(page)
  const rows = ['А','Б','В','Г'].map((name,i) => ({
    ...products[i],name,is_new:i%2===0,economics_7d:{turnover:[2,10,2,null][i]},
  }))
  await page.route(catalogApi,route => route.fulfill({json:{ok:true,products:rows}}))
  await mockTurnover(page, rows)
  await page.route(api + '/calculations**',route => route.fulfill({json:{ok:true,period_days:7,calculations:rows}}))
  await page.goto(path)
  await expect(page.getByText('Итого · 4')).toBeVisible()
  const requests: string[] = []
  page.on('request',req => { if (req.url().includes(api)) requests.push(req.url()) })
  const sort = page.getByLabel('Сортировка · ТО, ₽')
  const names = page.locator('tbody .ue1c-product-name')
  // When
  for (const order of ['БАВГ','АВБГ','БАВГ']) {
    await sort.press('Enter')
    await expect(names).toHaveText([...order])
  }
  async function select(label:string,value:string,action:string) {
    await page.getByRole('button',{name:'Фильтр · ' + label}).click()
    const menu = page.getByRole('dialog',{name:'Фильтр · ' + label})
    await menu.getByText('Сбросить',{exact:true}).click()
    await menu.getByRole('searchbox').fill(value)
    await menu.getByRole('checkbox').check()
    await menu.getByText(action,{exact:true}).click()
  }
  await select('Новинка','Обычный','OK')
  await select('ТО, ₽','10','Отмена')
  await expect(names).toHaveText(['Б','Г'])
  await select('ТО, ₽','10','OK')
  await expect(names).toHaveText(['Б'])
  await sort.press('Enter')
  await page.getByRole('button',{name:'Колонки'}).click()
  await page.getByLabel('Показатели · Экономика за период').click()
  const choice = page.getByRole('checkbox',{name:'ТО, ₽'})
  await choice.uncheck()
  await choice.check()
  // Then
  await expect(names).toHaveText(['Б','Г'])
  await expect(page.getByRole('columnheader',{name:'ТО, ₽'})).toHaveAttribute('aria-sort','none')
  expect(requests).toEqual([])
})

// allureid: 70108079-a688-4a36-8f59-bd463c30205d
test('ЯМ копирует идентификаторы и различает один артикул в двух магазинах', async ({page,context}) => {
  // Given
  await context.grantPermissions(['clipboard-write','clipboard-read'])
  await mockTable(page)
  const rows = [{...products[0],barcode:'1234567890123',reviews_count:17,is_new:null},{...products[1],barcode:null}]
  await page.route(catalogApi,route => route.fulfill({json:{ok:true,products:rows}}))
  await page.route(api + '/stock',route => route.fulfill({json:{ok:true,stock:rows}}))
  await page.goto(path)
  const north = page.locator('tbody tr').first()
  const south = page.locator('tbody tr').nth(1)
  await expect(north).toContainText('Не проверен')
  await expect(north).toContainText('оценка')
  await expect(south).not.toContainText('оценка')
  await expect(south.getByLabel('Нет фотографии')).toBeVisible()
  await expect(south.getByLabel(/Скопировать баркод/)).toHaveCount(0)
  // When
  for (const value of ['SKU-01','1234567890123']) {
    await north.getByRole('button',{name:new RegExp('Скопировать .*' + value)}).click()
    await expect.poll(() => page.evaluate(() => navigator.clipboard.readText())).toBe(value)
  }
  // Then
  for (const [row,slug] of [[north,'north'],[south,'south']] as const) {
    const request = page.waitForRequest(req => req.url().includes('/calculations') && req.url().includes('article='))
    const button = row.locator('.ue1c-product-name')
    if (slug === 'north') await button.press('Enter')
    else await button.click()
    expect(new URL((await request).url()).searchParams.get('store')).toBe(slug)
    await expect(page.locator('tr.is-selected')).toHaveCount(1)
    await expect(page.locator('tr.is-selected')).toContainText(slug)
    await page.getByLabel('Закрыть',{exact:true}).click()
  }
})

// allureid: e1431734-98b5-410a-b484-6329bc8c4309
test('ЯМ сохраняет оформление показателей после перестановки каналов и ДРР', async ({page}) => {
  // Given
  await mockTable(page)
  const rows = products.slice(0,3).map((row,i) => ({...row,advertising:{drr:[11,12,18][i]},
    current_economics:{roi:[-5,0,null][i],margin:[-2,0,null][i]},fbs:1,fbo:2,fulfillment:3,
    inbound:i===0?5:0,inbound_partial:i===0,inbound_message:'Часть поставок неизвестна'}))
  await mockTurnover(page, rows.map((row,index) => ({...row,economics_7d:{turnover:3 - index}})))
  await page.route(api + '/stock',route => route.fulfill({json:{ok:true,stock:rows}}))
  await page.route(api + '/calculations**',route => route.fulfill({json:{ok:true,period_days:7,calculations:rows}}))
  await page.goto(path)
  // When
  await page.getByRole('button',{name:'Колонки'}).click()
  await page.getByLabel('Показатели · Остатки').click()
  await page.getByLabel('Выше · FBO').click()
  await page.getByLabel('Показатели · Реклама за период').click()
  await page.getByLabel('Ниже · Общий ДРР, %').click()
  await page.getByLabel('Ниже · Общий ДРР, %').click()
  await page.getByRole('checkbox',{name:'Затраты, ₽'}).uncheck()
  await page.getByRole('button',{name:'Колонки'}).click()
  // Then
  const body = page.locator('tbody')
  await expect(body.locator('.ue1c-roi-negative')).toHaveText('-5%')
  await expect(body.locator('.ue1c-drr')).toHaveText(['11%','12%','18%'])
  await expect(body.locator('.ue1c-drr.is-medium')).toHaveText('12%')
  await expect(body.locator('.ue1c-drr.is-high')).toHaveText('18%')
  await expect(body.locator('tr').first().locator('.ue1c-stock-channel')).toHaveText(['2','1','3'])
  await expect(body.locator('td[title*="поставок"]').first()).toContainText('≥ 5')
  await expect(page.locator('.ue1c-totals-row th[title*="Неполные данные"]').first()).toBeVisible()
})

async function scaleTo(page:Page,label:string,value:number) {
  const input = page.getByLabel('Масштаб ' + label + ' в процентах')
  await input.fill(String(value))
  await input.press('Enter')
}

// allureid: f7caf118-04f8-488c-a154-ab17bedd7782
test('Ozon разрешает растягивать только комментарии', async ({page,browser,baseURL}) => {
  // Given
  await assignToggle(browser,baseURL!,flag,[2])
  await mockOzon(page)
  await page.goto(ozonPath)
  const handle = page.getByRole('button', { name: 'Изменить ширину · Комментарии', exact: true })
  const width = async () => (await page.getByRole('columnheader',{name:'Комментарии'}).boundingBox())!.width
  await expect(handle).toBeVisible()
  const initialWidth = await width()
  for (const scale of [100,120]) {
    await expect(handle).toHaveCount(1)
    await settings(page).click()
    await scaleTo(page,'шапки',scale)
    await settings(page).click()
    const base = initialWidth * scale / 100
    if (scale === 120) {
      await expect.poll(width).toBeCloseTo(base + 10, 1)
      await handle.press('ArrowLeft')
    }
    await expect.poll(width).toBeCloseTo(base, 1)
    // When
    const columns = page.locator('thead th[aria-sort]:not([data-column-group=comments])')
    const widths = () => columns.evaluateAll(cells => cells.map(cell => cell.getBoundingClientRect().width))
    const initial = await widths()
    for (const cell of await columns.all()) {
      await cell.getByRole('button', { name: /^Сортировка · / }).dispatchEvent('keydown',{key:'ArrowRight'})
      await cell.evaluate(th => {
        const {right,top} = th.getBoundingClientRect()
        for (const [type,x] of [['pointerdown',right-1],['pointermove',right+20],['pointerup',right+20]] as const) {
          th.dispatchEvent(new PointerEvent(type,{bubbles:true,clientX:x,clientY:top+5}))
        }
      })
    }
    expect(await widths()).toEqual(initial)
    await page.locator('.ue1c-table-wrap').evaluate(box => box.scrollLeft = 0)
    await page.getByRole('button',{name:'Фильтр · Комментарии'}).press('Tab')
    await expect(handle).toBeFocused()
    await handle.hover()
    const box = (await handle.boundingBox())!
    await page.mouse.move(box.x + 3,box.y + 5)
    await page.mouse.down()
    await page.mouse.move(box.x + 43,box.y + 5)
    await page.mouse.up()
    // Then
    await expect.poll(width).toBeCloseTo(base + 40,1)
    await handle.press('ArrowRight')
    expect(await width()).toBeCloseTo(base + 50,1)
    await handle.press('ArrowLeft')
    expect(await width()).toBeCloseTo(base + 40,1)
    for (let i=0;i<5;i++) await handle.press('ArrowLeft')
    expect(await width()).toBeCloseTo(base, 1)
    await handle.press('ArrowRight')
    await page.locator('.ue1c-table-wrap').evaluate(box => box.scrollLeft = box.scrollWidth)
    const edges = await page.locator('thead th[data-column-group=comments], tbody tr:first-child .ue1c-col-comments')
      .evaluateAll(cells => cells.map(cell => cell.getBoundingClientRect().right))
    expect(edges).toHaveLength(3)
    expect(Math.max(...edges)-Math.min(...edges)).toBeLessThan(1)
    const cells = page.locator('tbody tr:first-child td')
    expect((await cells.last().boundingBox())!.x).toBeGreaterThan((await cells.first().boundingBox())!.width)
    await page.reload()
    await expect(handle).toBeVisible()
    await expect.poll(width).toBeCloseTo(base + 10, 1)
    const cookie = (await page.context().cookies()).find(({name}) => name === ozonKey + '.comment-width')
    expect(cookie?.expires).toBeGreaterThan(Date.now() / 1000)
  }
  await settings(page).click()
  await page.getByRole('checkbox',{name:'Комментарии'}).uncheck()
  await expect(handle).toHaveCount(0)
})

// allureid: 96d1bf9d-2c55-4118-8575-314de9939670
test('Ozon различает одноимённые показатели при перестановке и скрытии', async ({page,browser,baseURL}) => {
  // Given
  await assignToggle(browser,baseURL!,flag,[2])
  await mockOzon(page)
  await page.route(ozonApi + 'ozon/metrics**',route => route.fulfill({json:{products:[{
    ...ozonRows[0], economics_7d:{turnover:110,roi:11},current_economics:{turnover:220,roi:22},
  }]}}))
  await page.goto(ozonPath)
  await settings(page).press('Enter')
  const current = page.getByRole('group',{name:'Текущая экономика',exact:true})
  const actual = page.getByRole('group',{name:'Экономика',exact:true})
  const cells = page.locator('tbody td[data-column-group=current]')
  const group = page.locator('.ue1c-group-row th[data-column-group=current]')
  // When
  await page.getByLabel('Показатели · Текущая экономика').click()
  await page.getByLabel('Показатели · Экономика',{exact:true}).click()
  await option(page,'Текущая экономика').getByLabel('Выше').click()
  await current.getByLabel('Выше · ROI, %').click()
  await option(page,'Текущая экономика').dragTo(option(page,'Экономика'))
  await actual.locator('.ue1c-column-option').first().dragTo(actual.locator('.ue1c-column-option').last())
  await current.getByRole('checkbox',{name:'ТО, ₽'}).uncheck()
  await actual.getByRole('checkbox',{name:'ROI, %'}).uncheck()
  await page.reload()
  // Then
  await expect(page.locator('col').first()).toHaveAttribute('data-column-group','product')
  await expect(page.locator('.ue1c-group-row th').nth(3)).toHaveAttribute('data-column-group','current')
  await expect(cells).toHaveText(['22%','—'])
  await expect(page.locator('tbody td[data-column-group=actual]')).toHaveText(['—','110'])
  await settings(page).click()
  await page.getByLabel('Показатели · Текущая экономика').click()
  await current.getByRole('checkbox',{name:/Маржа/}).uncheck()
  await expect(group).toHaveAttribute('colspan','1')
  await current.getByRole('checkbox',{name:/ROI/}).uncheck()
  await expect(group).toHaveCount(0)
  await option(page,'Текущая экономика').getByRole('checkbox').check()
  await expect(cells).toHaveText(['220','22%','—'])
})

// allureid: a6fd0e00-b7a1-40c1-b80a-515459c8bcff
test('Ozon снимает фильтр и сортировку скрытой маржи', async ({page,browser,baseURL}) => {
  // Given
  await assignToggle(browser,baseURL!,flag,[2])
  await mockOzon(page)
  const rows = ozonRows.filter(p => p.store_slug === 'north').slice(0,41).map((p,i) =>
    ({...p,economics_7d:{turnover:i+1,margin:i<21?1:2}}))
  await page.route(ozonApi + 'ozon/metrics**',route => route.fulfill({json:{products:[...rows,ozonRows[1]]}}))
  await page.goto(ozonPath)
  await expect(page.getByText('Итого · 42')).toBeVisible()
  await page.getByLabel('Магазин',{exact:true}).selectOption('north')
  await choose(page,'Маржа, ₽','1')
  await page.getByLabel('Сортировка · Маржа, ₽',{exact:true}).click()
  const margin = page.getByRole('columnheader',{name:'Маржа, ₽',exact:true})
  await expect(margin).toHaveAttribute('aria-sort','descending')
  await expect(margin.getByRole('button', { name: 'Сортировка · Маржа, ₽', exact: true })).toHaveCSS('background-color', 'rgba(0, 0, 0, 0)')
  await page.getByLabel('Следующая страница').click()
  await expect(turnover(page)).toHaveText('231')
  // When
  await settings(page).click()
  await page.getByLabel('Показатели · Экономика',{exact:true}).click()
  const check = page.getByRole('checkbox',{name:'Маржа, ₽',exact:true})
  await check.uncheck()
  // Then
  await expect(page.getByLabel('Магазин',{exact:true})).toHaveValue('north')
  await expect(page.getByText('Показано 1–20 из 41')).toBeVisible()
  await expect(turnover(page)).toHaveText('861')
  await expect(page.locator('tbody [data-value-column="4"]').first()).toHaveText('41')
  await check.check()
  await settings(page).click()
  await expect(margin).toHaveAttribute('aria-sort','none')
  await expect((await openFilter(page,'Маржа, ₽')).getByText('Показано: 2')).toBeVisible()
  await page.getByText('Отмена',{exact:true}).click()
  await page.locator('.ue1c-pagination').getByText('3',{exact:true}).click()
  await expect(page.locator('tbody [data-value-column="4"]')).toHaveText('1')
})

// allureid: 1256c642-fc7a-4d6a-9b53-1533e7ac917a
test('Ozon сохраняет независимые масштабы шапки и строк', async ({page,browser,baseURL}) => {
  // Given
  await assignToggle(browser,baseURL!,flag,[2])
  await mockOzon(page)
  await page.goto(ozonPath)
  await settings(page).click()
  const photo = page.locator('.ue1c-product-thumb').first()
  const initial = (await photo.boundingBox())!.height
  const heading = page.getByRole('columnheader',{name:'Комментарии'})
  const width = (await heading.boundingBox())!.width
  // When
  for (const [label,target] of [['шапки',120],['таблицы',150]] as const) {
    const input = page.getByLabel('Масштаб ' + label + ' в процентах')
    await expect(input).toHaveValue('100')
    for (const [action,step,limit] of [['Уменьшить',-10,50],['Увеличить',10,200]] as const) {
      const button = page.getByLabel(action + ' масштаб ' + label)
      for (let n=Number(await input.inputValue());n!==limit;n+=step) {
        await button.click()
        await expect(input).toHaveValue(String(n+step))
      }
      await expect(button).toBeDisabled()
    }
    await scaleTo(page,label,target)
    expect((await photo.boundingBox())!.height).toBeCloseTo(initial * (target===150?1.5:1),1)
    expect((await heading.boundingBox())!.width).toBeCloseTo(width * 1.2,1)
  }
  await page.reload()
  // Then
  await settings(page).click()
  await expect(page.getByLabel('Масштаб шапки в процентах')).toHaveValue('120')
  await expect(page.getByLabel('Масштаб таблицы в процентах')).toHaveValue('150')
  await expect(heading).toHaveCSS('font-size','14.4px')
  expect((await photo.boundingBox())!.height).toBeCloseTo(initial*1.5,1)
})

// allureid: 6e9e8192-71f9-415b-9046-4ecfaf7285af
test('Ozon возвращает первую страницу при вводе и очистке с ограничениями', async ({page,browser,baseURL}) => {
  // Given
  await assignToggle(browser,baseURL!,flag,[2])
  await mockOzon(page)
  const rows = ozonRows.slice(0,44).map((row,i) => ({...row,name:i<23 || i===43?'Лампа':'Стол',is_new:i!==0}))
  await page.route(ozonApi+'ozon/metrics**',route => route.fulfill({json:{products:rows}}))
  await page.route(comments,route => route.fulfill({json:{comments:rows.map((row,i) => ({...row,text:i===43?'Нет':'Да'}))}}))
  await page.goto(ozonPath)
  await page.getByLabel('Магазин',{exact:true}).selectOption('north')
  await page.getByLabel('Фильтр товаров').selectOption('new')
  await expect(page.getByText('Итого · 42')).toBeVisible()
  await choose(page,'Комментарии','Да')
  const next = page.getByLabel('Следующая страница')
  await next.click()
  // When
  await searchBox(page).fill('ламп')
  await expect(page.getByText('Показано 1–20 из 21')).toBeVisible()
  await next.click()
  await expect(page.locator('tbody tr')).toHaveCount(1)
  await searchBox(page).clear()
  // Then
  await expect(page.getByText('Показано 1–20 из 41')).toBeVisible()
  await expect(page.getByLabel('Фильтр товаров')).toHaveValue('new')
  await expect(page.getByLabel('Магазин',{exact:true})).toHaveValue('north')
})

// allureid: 2d843abf-b12f-491b-94cc-84995bb83044
test('Ozon предлагает уникальные варианты со всех страниц без собственного фильтра', async ({page,browser,baseURL}) => {
  // Given
  await assignToggle(browser,baseURL!,flag,[2])
  await mockOzon(page)
  const rows = ozonRows.slice(0,23).map((row,i) => ({...row,name:i===22?'Стол':'Лампа',
    economics_7d:{turnover:22-i,margin:i===21?2:1}}))
  await page.route(ozonApi+'ozon/metrics**',route => route.fulfill({json:{products:rows}}))
  await page.route(comments,route => route.fulfill({json:{comments:rows.map((row,i) => ({...row,text:i<20?'А':['Б','В','Г'][i-20]}))}}))
  await page.goto(ozonPath)
  await searchBox(page).fill('ламп')
  await choose(page,'Маржа, ₽','1')
  // When
  await choose(page,'Комментарии','Б')
  await expect(turnover(page)).toHaveText('2')
  const menu = await openFilter(page,'Комментарии')
  await expect(menu.locator('.tf-value-item span')).toHaveText(['А','Б'])
  await menu.getByRole('searchbox').fill('zzz')
  await expect(menu.getByText('Нет значений')).toBeVisible()
  await menu.getByRole('searchbox').clear()
  await menu.getByLabel('Б',{exact:true}).uncheck()
  await menu.getByLabel('А',{exact:true}).check()
  await menu.getByText('Отмена').click()
  // Then
  await expect(turnover(page)).toHaveText('2')
  await openFilter(page,'Комментарии')
  await expect(menu.getByLabel('Б',{exact:true})).toBeChecked()
  await expect(menu.getByLabel('А',{exact:true})).not.toBeChecked()
  await menu.getByText(/Выбрать все/).click()
  await menu.getByText('OK').click()
  await expect(turnover(page)).toHaveText('252')
  await expect(page.getByText('Итого · 21')).toBeVisible()
})

// allureid: 452ec01b-40ec-4cfb-84ae-b20dffa5734f
test('Ozon различает ноль и отсутствие маржи', async ({page,browser,baseURL}) => {
  // Given
  await assignToggle(browser,baseURL!,flag,[2])
  await mockOzon(page)
  const rows = ozonRows.slice(0,4).map((row,i) => ({...row,economics_7d:{turnover:40-10*i,margin:[0,null,10,100][i]}}))
  await page.route(ozonApi+'ozon/metrics**',route => route.fulfill({json:{products:rows}}))
  await page.goto(ozonPath)
  // When
  await choose(page,'Маржа, ₽','0')
  await expect(turnover(page)).toHaveText('40')
  await choose(page,'Маржа, ₽','(пусто)')
  await expect(turnover(page)).toHaveText('30')
  await choose(page,'Маржа, ₽','(пусто)','0')
  // Then
  await expect(turnover(page)).toHaveText('70')
  await expect(page.locator('tbody tr')).toHaveCount(2)
})

async function captureGrid(page:Page, name:string) {
  const box = page.locator('.ue1c-table-wrap')
  await box.evaluate(el => el.scrollTo(0,0))
  await page.evaluate(async () => {
    await document.fonts.ready
    await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))
  })
  const bounds = await page.locator('.economics-table tbody tr:first-child td').evaluateAll(cells => cells.map(cell => {
    const {left,right,width} = cell.getBoundingClientRect()
    return [cell.getAttribute('data-value-column') ?? cell.className,left,right,width]
  }))
  console.log(name, JSON.stringify(bounds))
  for (const fraction of [.5,1,0]) {
    const gap = await box.evaluate((el,f) => {
      el.scrollTo(f*(el.scrollWidth-el.clientWidth),f*(el.scrollHeight-el.clientHeight))
      const row = el.querySelector('tbody tr')!
      return row.lastElementChild!.getBoundingClientRect().left-row.firstElementChild!.getBoundingClientRect().right
    },fraction)
    if (fraction === 1) expect.soft(gap).toBeGreaterThanOrEqual(-1)
    await page.screenshot({path:test.info().outputPath(name + fraction + '.png')})
  }
  await page.locator('tbody .ue1c-product-name').first().press('Enter')
  const close = page.locator('.ue1c-drawer .ue1c-close')
  await expect(close).toBeVisible()
  await page.screenshot({path:test.info().outputPath(name + '-card.png')})
  await close.click()
  await expect(close).toBeHidden()
  await expect.poll(async () => (await grid(page)).every((width,i) =>
    Math.abs(width - Number(bounds[i][3])) <= 1)).toBe(true)
}

type WidthFixture = { page:Page; browser:import('@playwright/test').Browser; baseURL?:string }
type Sample = {
  code?:string; turnover?:number|null; margin?:number|null; roi?:number; delivered?:number
  turnoverCoverage?:Coverage
}

async function widthTable({page,browser,baseURL}:WidthFixture, ozon:boolean) {
  await page.setViewportSize(viewport(1440))
  const publication = ozon ? {version:'1',published_at:'2026-10-01T10:00:00Z'} : undefined
  if (ozon) {
    await assignToggle(browser,baseURL!,flag,[2])
    await mockOzon(page)
    await page.route(ozonApi+'ozon/table-version**',route=>route.fulfill({json:publication}))
    await page.route(ozonApi+'ozon/table-events**',route=>route.fulfill({status:204}))
  } else await mockTable(page)
  let data: typeof ozonRows = []
  const firstRows = ozon ? ozonApi+'ozon/catalog**' : turnoverApi+'**'
  const metrics = ozon ? ozonApi+'ozon/metrics**' : api+'/calculations**'
  await page.route(ozon ? ozonApi+'ozon/catalog**' : catalogApi, route =>
    route.fulfill({json:{ok:true,products:data}}))
  if (!ozon) await page.route(turnoverApi + '**', route =>
    route.fulfill({json:turnoverJson(data,new URL(route.request().url()).searchParams)}))
  await page.route(metrics, route => {
    const days = Number(new URL(route.request().url()).searchParams.get('period_days'))
    return route.fulfill({json:{ok:true,period_days:days,calculations:data,products:data,publication}})
  })
  const cell = (id:string) => page.locator('[data-value-column="'+id+'"]').first()
  const code = cell(ozon?'15':'tag:4')
  const amount = cell(ozon?'5':'actual:1')
  const week = cell(ozon?'14':'tag:3')
  function prepare(count:number, sample:(i:number)=>Sample) {
    data = ozonRows.slice(0,count).map((row,i) => {
      const {code='U',margin=0,turnover=1,roi=2,delivered=1,turnoverCoverage} = sample(i)
      return {...row,name:i===100?'Последний':'KEEP '+i,store_slug:i===100?'south':'north',article:'ITEM-'+String(i).padStart(3,'0'),
        is_new:i!==100,tag_data:{code,ends:'W21 2027',status:'Мало',goal_day:6},
        advertising:{...row.advertising,delivered},
        current_economics:{margin:3195.70,roi},
        economics_7d:{...row.economics_7d,margin,turnover,turnover_coverage:turnoverCoverage,roi:12345678.91}}
    })
  }
  async function load(count:number, sample:(i:number)=>Sample) {
    prepare(count,sample)
    await page.goto(ozon?ozonPath:path+'?period_days=7')
    await expect(code).toHaveText(sample(0).code ?? 'U')
    await expect(page.getByText('Итого · '+count,{exact:true})).toBeVisible()
    await expect(page.locator('tbody .economics-skeleton')).toHaveCount(0)
    await page.evaluate(() => document.fonts.ready)
  }
  return {load,prepare,code,amount,week,firstRows,metrics}
}

const pixels = (cell:ReturnType<Page['locator']>) => cell.evaluate(e=>e.getBoundingClientRect().width)
const grid = (page:Page) => page.locator('col').evaluateAll(cols=>cols.map(c=>c.getBoundingClientRect().width))
const lines = (cell:ReturnType<Page['locator']>) => cell.evaluate(el=>{
  const range = document.createRange()
  range.selectNodeContents(el.querySelector('strong') ?? el.querySelector('.metric-badge') ?? el)
  return new Set([...range.getClientRects()].map(r=>r.top)).size
})

async function checkAmounts(f:WidthFixture, ozon:boolean) {
  // Given
  const {load,amount,code} = await widthTable(f,ozon)
  await load(14,i=>({margin:[10,-10,null][i]}))
  const base = await pixels(amount)
  // When
  await load(14,i=>({margin:[10,-10000000000.75,9999999990.75,null][i]}))
  const wide = await pixels(amount)
  console.log('margin',base,wide,'code',await pixels(code))
  // Then
  expect.soft(wide).toBeGreaterThan(base)
  expect.soft(await pixels(code)).toBeLessThan(wide)
  expect.soft(await lines(f.page.locator('td').filter({hasText:/-10\s000\s000\s000,75/}).first())).toBe(1)
  await load(14,()=>({code:'IIIIIIIIII'}))
  const narrow = await pixels(code)
  await load(14,()=>({code:'WWWWWWWWWW',margin:123456789012.75}))
  expect.soft(await pixels(code)).toBeGreaterThan(narrow)
  expect(await lines(amount)).toBe(2)
  expect(await lines(f.page.locator('.ue1c-totals-row [data-column-group=actual]').nth(1))).toBe(2)
}

async function checkTotal(f:WidthFixture, ozon:boolean) {
  // Given
  const {load} = await widthTable(f,ozon)
  const total = turnover(f.page)
  await load(101,i=>({turnover:i?0:9999999.99}))
  const base = await pixels(total)
  // When
  await load(101,()=>({turnover:9999999.99}))
  const wide = await pixels(total)
  console.log('total',base,wide,await total.textContent())
  // Then
  expect.soft(wide).toBeGreaterThan(base)
  await expect(total).toContainText(/1\s009\s999\s998,99/)
  expect.soft(await lines(total)).toBe(1)
  for(let i=0;i<5;i++) await f.page.getByLabel('Следующая страница').click()
  expect(await pixels(total)).toBe(wide)
  await load(101,i=>({turnover:i?0:9999999.99}))
  expect(await pixels(total)).toBe(base)
}

async function checkHeader(f:WidthFixture, ozon:boolean) {
  // Given
  const {page} = f
  const {load,week} = await widthTable(f,ozon)
  await page.setViewportSize(mobile)
  await load(14,()=>({}))
  // When
  await page.getByRole('button',{name:'Фильтр · Сток закончится',exact:true}).press('Enter')
  await page.getByText('Отмена',{exact:true}).click()
  // Then
  const values = page.locator('.economics-table :is(tbody td, .ue1c-totals-row th)')
  expect(await values.evaluateAll(cells => [...new Set(cells.map(cell => getComputedStyle(cell).textAlign))])).toEqual(['left'])
  const numbers = page.locator('.economics-table :is(td.ue1c-num, .ue1c-totals-row th)')
  await expect(numbers.locator('.metric-badge')).toHaveCount(0)
  const inset = page.locator('.economics-table :is(tbody td, .ue1c-totals-row th):not(:first-child)')
  expect(await inset.evaluateAll(cells => [...new Set(cells.map(cell => getComputedStyle(cell).paddingLeft))])).toEqual(['3px'])
  const metrics = page.locator('.economics-table :is(td.ue1c-newness, td:has(.ue1c-code-pill), td:has(.ue1c-tag-status))')
  await expect(metrics).toHaveCount(42)
  expect(await metrics.evaluateAll(cells => cells.filter(cell => {
    const badge = cell.querySelector(':scope > .metric-badge')
    if (!badge) return true
    const style = getComputedStyle(badge)
    return style.justifyContent !== 'center' || style.alignItems !== 'center' || style.textAlign !== 'center'
      || style.backgroundColor === 'rgba(0, 0, 0, 0)' || badge.scrollWidth > badge.clientWidth + 1
  }).map(cell => cell.textContent).slice(0, 5))).toEqual([])
  await expect(week).toHaveText('W21 2027')
  await expect(page.getByRole('columnheader',{name:'Сток закончится'})).toContainText('Сток до')
  expect(await lines(week)).toBe(2)
  const badge = page.locator('.ue1c-newness').first()
  const margin = page.locator(ozon?'[data-value-column="2"]':'[data-value-column="current:0"]').first()
  const roi = page.locator(ozon?'[data-value-column="3"]':'[data-value-column="current:1"]').first()
  const sizes = [await pixels(badge),await pixels(margin),await pixels(roi)]
  console.log('Compact columns',sizes)
  expect.soft(sizes[0]).toBeLessThanOrEqual(66)
  expect.soft(sizes[1]).toBeLessThanOrEqual(68)
  expect.soft(sizes[2]).toBeLessThanOrEqual(44)
  for(const item of [badge.locator('.ue1c-new-badge'),margin,roi]) expect(await lines(item)).toBe(1)
  expect(await page.locator('.ue1c-header-group').evaluateAll(cells=>cells.filter(c=>
    c.scrollWidth > c.clientWidth + 1 || c.clientHeight > 30).map(c=>c.textContent))).toEqual([])
  expect(await page.locator('thead th[aria-sort]').evaluateAll(cells=>cells.filter(c=>c.scrollWidth>c.clientWidth+1).map(c=>c.ariaLabel))).toEqual([])
  await page.setViewportSize(viewport(856))
  await load(14,()=>({roi:336.39}))
  await expect(roi).toHaveText('336,39%')
  expect(await lines(roi)).toBe(1)
  expect(await lines(margin)).toBe(1)
  expect(await pixels(roi)).toBeGreaterThan(sizes[2])
  console.log('Compact 856',await pixels(badge),await pixels(margin),await pixels(roi))
  await page.setViewportSize({width:1052,height:941})
  await load(101,i=>({roi:i===100?2318.31:577.59}))
  await settings(page).click()
  await scaleTo(page,'таблицы',90)
  await settings(page).click()
  const roiSize = await roi.locator('strong').evaluate(node => getComputedStyle(node).fontSize)
  const stable = await grid(page)
  for(let i=0;i<5;i++) await page.getByLabel('Следующая страница').click()
  const outlier = page.locator(ozon?'[data-value-column="3"]':'[data-value-column="current:1"]').last()
  await expect(outlier).toHaveText(/2\s318,31%/)
  await expect(outlier.locator('strong')).toHaveCSS('font-size',roiSize)
  expect(await lines(outlier)).toBe(1)
  expect(await grid(page)).toEqual(stable)
  let release!: () => void
  const css = new Promise<void>(resolve => { release = resolve })
  await page.route('**/shared/dashboard.css*',async route=>{
    await css
    await route.continue()
  })
  await page.reload({waitUntil:'domcontentloaded'})
  await expect(roi).toHaveText('577,59%')
  release()
  await page.waitForLoadState('load')
  await expect.poll(()=>grid(page)).toEqual(stable)

  await page.setViewportSize(mobile)
  const measuredIds = ozon ? ['4', '5', '6'] : ['current:0', 'current:1']
  const measuredGroup = ozon ? 'Экономика' : 'Текущая экономика'
  const comment = option(page, 'Комментарии')
  const measuredWidths = () => Promise.all(measuredIds.map(id =>
    pixels(page.locator(`tbody [data-value-column="${id}"]`).first()),
  ))
  const beforeMove = await measuredWidths()
  await settings(page).click()
  await comment.getByRole('button', { name: 'Ниже', exact: true }).click()
  await expect(page.locator('.ue1c-group-row th').nth(2)).toContainText(measuredGroup)
  await settings(page).click()
  const afterMove = await measuredWidths()
  for (const [index, id] of measuredIds.entries()) {
    expect(Math.abs(afterMove[index] - beforeMove[index]), id + ' после перемещения комментариев').toBeLessThanOrEqual(1)
  }
}

async function checkPages(f:WidthFixture, ozon:boolean) {
  // Given
  const {page} = f
  const {load,code} = await widthTable(f,ozon)
  await load(101,()=>({}))
  const base = await pixels(code)
  await load(101,i=>i===100?{code:'WWWWWWWWWWWW',turnover:0}:{})
  const initial = await grid(page)
  const wide = await pixels(code)
  // When
  for(const size of [20,50,100]) {
    await page.getByLabel('Товаров на странице').selectOption(String(size))
    for(let i=0;i<100/size;i++) await page.getByLabel('Следующая страница').click()
    await expect(code).toHaveText('WWWWWWWWWWWW')
    expect(await grid(page)).toEqual(initial)
    for(let i=0;i<100/size;i++) await page.getByLabel('Предыдущая страница').click()
  }
  await searchBox(page).fill('KEEP')
  // Then
  await expect(page.getByText('Итого · 100')).toBeVisible()
  expect.soft(wide).toBeGreaterThan(base)
  expect(await pixels(code)).toBe(base)
  await searchBox(page).clear()
  expect(await pixels(code)).toBe(wide)
  const store = page.getByLabel('Магазин',{exact:true})
  const segment = async (active:boolean) => {
    if (ozon) await page.getByLabel('Фильтр товаров').selectOption(active?'new':'in_stock')
    else await page.getByRole('button',{name:active?'Новинки':'Все',exact:true}).click()
  }
  for(const filter of [
    (active:boolean)=>choose(page,'Код товара',...(active?['U']:[])),
    (active:boolean)=>store.selectOption(active?'north':ozon?'all':''),
    segment,
  ]) {
    await filter(true)
    await expect(page.getByText('Итого · 100')).toBeVisible()
    await expect.poll(()=>pixels(code)).toBe(base)
    await filter(false)
    await expect(page.getByText('Итого · 101')).toBeVisible()
    await expect.poll(()=>pixels(code)).toBe(wide)
  }
}

async function checkRecovery(f:WidthFixture, ozon:boolean) {
  // Given
  const {page} = f
  const {load,prepare,code,metrics} = await widthTable(f,ozon)
  await load(2,()=>({code:'Ж'.repeat(300),turnover:null}))
  const base = await pixels(turnover(page))
  // When
  let release!: () => void
  const delay = new Promise<void>(resolve => { release = resolve })
  await page.route(metrics,async route=>{
    await delay
    await route.fulfill({status:500,json:{ok:false,error:'Ошибка'}})
  },{times:1})
  await page.reload()
  await expect(page.getByRole('columnheader',{name:'Код товара'})).toBeVisible()
  release()
  await page.getByText('Повторить',{exact:true}).first().click()
  await expect(code).toHaveText('Ж'.repeat(300))
  await searchBox(page).fill('no-such-product')
  await expect(page.locator('tbody .ue1c-product-name')).toHaveCount(0)
  await searchBox(page).clear()
  prepare(2,()=>({code:'Ж'.repeat(300),turnover:9999999999.99}))
  await choosePeriod(page, '14')
  await expect(turnover(page)).toContainText(/19\s999\s999\s999,98/)
  // Then
  expect.soft(await pixels(turnover(page))).toBeGreaterThan(base)
  await expect(code).toHaveText('Ж'.repeat(300))
  expect(await pixels(code)).toBeLessThan(250)
  expect(await code.evaluate(c=>c.scrollWidth-c.clientWidth)).toBeLessThanOrEqual(1)
}

async function checkScales(f:WidthFixture, ozon:boolean) {
  // Given
  const {page} = f
  const {load} = await widthTable(f,ozon)
  await page.addInitScript(() => {
    const original = CanvasRenderingContext2D.prototype.measureText
    const widths = {calls:0, writes:[] as string[]}
    Object.assign(window,{widths})
    CanvasRenderingContext2D.prototype.measureText = function(value) {
      widths.calls++
      return original.call(this,value)
    }
    const save = Storage.prototype.setItem
    Storage.prototype.setItem = function(key,value) {
      if (this === localStorage) widths.writes.push(key)
      save.call(this,key,value)
    }
  })
  const stats = () => page.evaluate(() => (window as Window & {
    widths:{calls:number; writes:string[]}
  }).widths)
  await load(101,i=>({turnover:9999999.99,code:i?'U':'WWWWWWWWWWWW'}))
  const requests:string[]=[]
  page.on('request',req=>{if(req.url().includes('/api/')&&!req.url().includes('table-version')) requests.push(req.url())})
  await settings(page).click()
  // When
  for(const header of [50,200,100]) {
    await scaleTo(page,'шапки',header)
    const widths = await grid(page)
    for(const scale of [50,200,100]) {
      await scaleTo(page,'таблицы',scale)
      expect(await grid(page)).toEqual(widths)
    }
    expect.soft(await lines(turnover(page))).toBe(1)
  }
  await settings(page).click()
  // Then
  await expect(page.locator('tbody tr')).toHaveCount(20)
  if (!ozon) await expect(page.locator('textarea').first()).toBeEnabled()
  const initial = await stats()
  expect(initial.calls).toBeGreaterThan(0)
  await page.getByLabel('Следующая страница').click()
  await page.getByLabel('Предыдущая страница').click()
  const resize = page.getByRole('button', { name: 'Изменить ширину · Комментарии', exact: true })
  await resize.hover()
  await resize.press('ArrowRight')
  if(ozon) {
    const before = await grid(page)
    await page.locator('textarea').first().fill('Длинный текст '.repeat(20))
    expect(await grid(page)).toEqual(before)
  }
  expect(requests).toEqual([])
  expect(await stats()).toEqual(initial)
  const saved = await page.evaluate(key=>JSON.parse(localStorage.getItem(key)!),ozon?ozonKey:yandexKey)
  expect(saved).not.toHaveProperty('widths')
}

// allureid: a3f9a100-244e-4620-90cd-32257f92f212
test('Ш01Я · Ш1. ЯМ · Ширина значения', async ({page,browser,baseURL}) => {
  await checkAmounts({page,browser,baseURL}, false)
})

// allureid: a3943e2c-2e11-4920-8dc4-82df3bb3aa5e
test('Ш02Я · Ш1. ЯМ · Ширина итога', async ({page,browser,baseURL}) => {
  await checkTotal({page,browser,baseURL}, false)
})

// allureid: 01cb1e77-1060-4294-b289-a4953f6b684e
test('Ш03Я · Ш2, Ш3. ЯМ · Заголовки и порядок', async ({page,browser,baseURL}) => {
  await checkHeader({page,browser,baseURL}, false)
})

// allureid: 8c9cb6c8-5d49-4237-9370-7d84db7b096b
test('Ш04Я · Ш3. ЯМ · Максимум за пределами страницы', async ({page,browser,baseURL}) => {
  await checkPages({page,browser,baseURL}, false)
})

// allureid: b096f080-3d3e-4b85-bcb3-5a1f2817ca44
test('Ш05Я · Ш4. ЯМ · Состояния и восстановление', async ({page,browser,baseURL}) => {
  await checkRecovery({page,browser,baseURL}, false)
})

// allureid: c27a48c6-5f3e-49d2-814c-0a7336f654ce
test('Ш06Я · Ш4. ЯМ · Масштабы и комментарии', async ({page,browser,baseURL}) => {
  await checkScales({page,browser,baseURL}, false)
})

// allureid: e9b0cdfe-6cce-4b6d-bf70-392475bdf4e1
test('Ш01О · Ш1. Ozon · Ширина значения', async ({page,browser,baseURL}) => {
  await checkAmounts({page,browser,baseURL}, true)
})

// allureid: dd0f44df-be0e-410b-8d85-4c435f6cfaf3
test('Ш02О · Ш1. Ozon · Ширина итога', async ({page,browser,baseURL}) => {
  await checkTotal({page,browser,baseURL}, true)
})

// allureid: eb810234-e99c-4663-9073-fc25258fdd52
test('Ш03О · Ш2, Ш3. Ozon · Заголовки и порядок', async ({page,browser,baseURL}) => {
  await checkHeader({page,browser,baseURL}, true)
})

// allureid: 7657c494-7953-4710-b2c3-25bb1289156f
test('Ш04О · Ш3. Ozon · Максимум за пределами страницы', async ({page,browser,baseURL}) => {
  await checkPages({page,browser,baseURL}, true)
})

// allureid: 319b99cb-4f50-44e3-8a86-61c0c06d656c
test('Ш05О · Ш4. Ozon · Состояния и восстановление', async ({page,browser,baseURL}) => {
  await checkRecovery({page,browser,baseURL}, true)
})

// allureid: 5e4bcac9-d823-44ff-a5a7-4a3be55e8ae0
test('Ш06О · Ш4. Ozon · Масштабы и комментарии', async ({page,browser,baseURL}) => {
  await checkScales({page,browser,baseURL}, true)
})

const deliveredLabel = 'Доставлено, шт.'
const deliveredSamples = [6, 12, 24, 58, 27]
const headingById = (page: Page, id: string) => page.locator(`[data-measure-role="heading"][data-measure-id="${id}"]`)
const totalById = (page: Page, id: string) => page.locator(`[data-measure-role="total"][data-measure-id="${id}"]`)
const cellsById = (page: Page, id: string) => page.locator(`tbody [data-measure-id="${id}"]`)

async function textLayout(labels: Locator) {
  return labels.evaluateAll(elements => elements.map(element => {
    const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT)
    const rows = new Map<number, {text: string; left: number; right: number; bottom: number}>()
    const range = document.createRange()
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      for (const [index, char] of [...node.textContent!].entries()) {
        range.setStart(node, index)
        range.setEnd(node, index + 1)
        const rect = [...range.getClientRects()].findLast(box => box.width > 0)
        if (!rect) continue
        const row = rows.get(rect.top) ?? {text: '', left: rect.left, right: rect.right, bottom: rect.bottom}
        row.text += char === '\u00ad' ? '-' : char
        row.left = Math.min(row.left, rect.left)
        row.right = Math.max(row.right, rect.right)
        rows.set(rect.top, row)
      }
    }
    const {left, right, bottom} = element.closest('th, td')!.getBoundingClientRect()
    return {
      bounds: {left, right, bottom},
      name: element.textContent ?? '',
      rows: [...rows.values()].map(row => ({...row, text: row.text.trim()})),
    }
  }))
}

function expectTextLayoutToFit({rows, bounds, name}: Awaited<ReturnType<typeof textLayout>>[number]) {
  expect(rows.length, name).toBeGreaterThan(0)
  expect(rows.length, name).toBeLessThanOrEqual(2)
  for (const row of rows) {
    expect(row.left, name).toBeGreaterThanOrEqual(bounds.left - 1)
    expect(row.right, name).toBeLessThanOrEqual(bounds.right + 1)
    expect(row.bottom, name).toBeLessThanOrEqual(bounds.bottom + 1)
  }
}

async function expectTextToFit(label: Locator) {
  await expect(label).toBeVisible()
  const [layout] = await textLayout(label)
  expectTextLayoutToFit(layout)
  return layout.rows
}

async function attachHeading(info: import('@playwright/test').TestInfo, heading: Locator, name: string) {
  const screenshot = info.outputPath(name + '.png')
  await heading.screenshot({path: screenshot})
  await info.attach(name, {path: screenshot, contentType: 'image/png'})
}

async function revealHeading(heading: Locator) {
  await heading.evaluate(element => {
    const wrap = element.closest('.ue1c-table-wrap')!
    const sticky = wrap.querySelector('.ue1c-group-row th:first-child')!.getBoundingClientRect()
    wrap.scrollLeft += element.getBoundingClientRect().left - sticky.right - 8
  })
}

async function deliveryGeometry(page: Page) {
  const heading = headingById(page, 'actual:3')
  const width = await pixels(heading)
  const bounds = await page.locator('[data-measure-id="actual:3"]').evaluateAll(cells => cells.map(cell => {
    const table = cell.closest('table')!.getBoundingClientRect()
    const {left, right} = cell.getBoundingClientRect()
    return [left - table.left, right - table.left]
  }))
  for (const [left, right] of bounds) {
    expect(Math.abs(left - bounds[0][0])).toBeLessThanOrEqual(1)
    expect(Math.abs(right - bounds[0][1])).toBeLessThanOrEqual(1)
  }
  return {width, bounds}
}

// allureid: ce6e7584-8d67-402a-bd15-ff7f6ca5d631
test('ПЗ01 · ЯМ · Компактная колонка доставок', async ({page,browser,baseURL}, info) => {
  // Given
  const {load} = await widthTable({page,browser,baseURL}, false)
  await page.setViewportSize(mobile)
  await load(5, i => ({delivered: deliveredSamples[i]}))
  const heading = headingById(page, 'actual:3')
  const label = heading.getByRole('button', {name: deliveredLabel, exact: true})
  const wrap = page.getByRole('region', {name: 'Прокрутка таблицы товаров'})
  expect(await wrap.evaluate(el => el.scrollWidth - el.clientWidth)).toBeGreaterThan(0)

  // When
  await revealHeading(heading)
  const geometry = await deliveryGeometry(page)
  const rows = await expectTextToFit(label)
  const environment = await label.evaluate(element => {
    const style = getComputedStyle(element)
    const probe = document.createElement('span')
    probe.lang = document.documentElement.lang
    probe.textContent = 'Доставлено,'
    probe.style.cssText = 'position:fixed;visibility:hidden;width:1px;hyphens:auto'
    document.body.append(probe)
    const range = document.createRange()
    range.selectNodeContents(probe)
    const russianHyphenation = new Set([...range.getClientRects()].map(rect => rect.top)).size > 1
    probe.style.font = style.font
    probe.style.width = 'max-content'
    probe.style.hyphens = 'none'
    const unbrokenWordWidth = probe.getBoundingClientRect().width
    probe.remove()
    return {russianHyphenation, unbrokenWordWidth, font: style.fontFamily, fontSize: style.fontSize}
  })
  const measurement = {chromium: browser.version(), ...environment, ...geometry, lines: rows.map(row => row.text)}
  console.log('ПЗ01', JSON.stringify(measurement))
  await info.attach('Замер ПЗ01', {body: JSON.stringify(measurement), contentType: 'application/json'})
  await attachHeading(info, heading, 'delivery-heading')

  // Then
  expect(rows.map(row => row.text)).toEqual(['Достав-', 'лено, шт.'])
  expect(geometry.width).toBeLessThan(environment.unbrokenWordWidth)
  const delivered = cellsById(page, 'actual:3')
  await expect(delivered).toHaveText(deliveredSamples.map(String))
  await expect(totalById(page, 'actual:3')).toHaveText('127')
  for (const cell of [...await delivered.all(), totalById(page, 'actual:3')]) {
    expect(await lines(cell)).toBe(1)
    await expectTextToFit(cell)
  }

  // Chromium has no language dictionary for zxx. Keep all other layout inputs identical.
  await page.evaluate(() => { document.documentElement.lang = 'zxx' })
  await page.setViewportSize({...mobile, height: mobile.height + 1})
  await page.setViewportSize(mobile)
  const [fallbackLayout] = await textLayout(label)
  expectTextLayoutToFit(fallbackLayout)
  expect(fallbackLayout.rows.map(row => row.text)).toEqual(['Достав-', 'лено, шт.'])
  const fallback = await deliveryGeometry(page)
  console.log('ПЗ01 без словаря', JSON.stringify(fallback))
  await revealHeading(heading)
  await attachHeading(info, heading, 'delivery-heading-without-dictionary')
})

// allureid: d6cd8f49-1ac2-4ee6-9e78-6013fa7b71f9
test('ПЗ02 · ЯМ · Ширина длинного значения и итога доставок', async ({page,browser,baseURL}) => {
  // Given
  const {load} = await widthTable({page,browser,baseURL}, false)
  await page.setViewportSize(mobile)
  const formatCount = (value: number) => value.toLocaleString('ru-RU').replace(/\s/g, ' ')
  const total = totalById(page, 'actual:3')
  const first = cellsById(page, 'actual:3').first()
  const heading = headingById(page, 'actual:3')
  async function measure(sample: (i: number) => number, expectedTotal: number) {
    await load(21, i => ({delivered: sample(i)}))
    await expect(first).toHaveText(formatCount(sample(0)))
    await expect(total).toHaveText(formatCount(expectedTotal))
    await expectTextToFit(first)
    await expectTextToFit(total)
    await expectTextToFit(heading.getByRole('button', {name: deliveredLabel, exact: true}))
    const actions = heading.locator('.economics-column-actions')
    expect(await pixels(actions)).toBeLessThan(await pixels(heading))
    return (await deliveryGeometry(page)).width
  }

  // When
  await load(21, () => ({}))
  await settings(page).click()
  await scaleTo(page, 'шапки', 50)
  await settings(page).click()
  const shortRow = await measure(i => i ? 5878894 : 5878909, 123456789)
  const longRow = await measure(i => i ? 0 : 123456789, 123456789)
  await settings(page).click()
  await scaleTo(page, 'шапки', 100)
  await settings(page).click()
  const shortTotal = await measure(i => i ? 0 : 9999999, 9999999)
  const longTotal = await measure(() => 9999999, 209999979)

  // Then
  console.log('ПЗ02', {shortRow, longRow, shortTotal, longTotal})
  expect(longRow).toBeGreaterThan(shortRow)
  expect(longTotal).toBeGreaterThan(shortTotal)
  await page.getByLabel('Следующая страница').click()
  await expect(cellsById(page, 'actual:3')).toHaveCount(1)
  await expect(total).toHaveText(formatCount(209999979))
  expect((await deliveryGeometry(page)).width).toBeCloseTo(longTotal, 0)
})

// allureid: f8803603-cf03-415e-8762-49d8734b9d39
test('ПЗ03 · ЯМ · Фактические строки всех видов подписей', async ({page,browser,baseURL}, info) => {
  // Given
  const {load} = await widthTable({page,browser,baseURL}, false)
  await page.setViewportSize(mobile)
  await load(5, i => ({delivered: deliveredSamples[i]}))
  await settings(page).click()
  await page.getByLabel('Показатели · Текущая экономика').click()
  await page.getByRole('checkbox', {name: 'Маржа на шт., ₽', exact: true}).uncheck()
  const group = page.locator('.ue1c-header-group[data-measure-id="current"]')
  await expect(group).toHaveAttribute('colspan', '1')
  const controls = [
    ['Факт прош. недели', 'Факт прош. недели'],
    ['Сток закончится', 'Сток до'],
    [deliveredLabel, deliveredLabel],
    ['В пути на склады FBO', 'В пути на склады FBO'],
    ['ТО, ₽', 'ТО, ₽'],
    ['ROI, %', 'ROI, %'],
  ]

  // When / Then
  for (const scale of [50, 100, 200]) {
    await scaleTo(page, 'шапки', scale)
    for (const [name, text] of controls) {
      const cell = page.getByRole('columnheader', {name, exact: true}).first()
      const rows = await expectTextToFit(cell.locator('[data-measure-part="label"]'))
      expect(rows.map(row => row.text).join('').replace(/[-\s]/g, '')).toBe(text.replace(/\s/g, ''))
      for (const unit of text.match(/FBO|ROI|шт\.|₽|%/g) ?? []) {
        expect(rows.some(row => row.text.includes(unit)), text).toBe(true)
      }
    }
    const groupRows = await expectTextToFit(group)
    expect(groupRows.map(row => row.text).join('').replace(/[-\s]/g, '')).toMatch(/^Текущаяэкономика$/i)
    expect(await pixels(group)).toBeCloseTo(await pixels(headingById(page, 'current:1')), 0)
  }
  await page.evaluate(() => {
    document.documentElement.lang = 'zxx'
    window.dispatchEvent(new Event('resize'))
  })
  const fallbackGroupRows = await expectTextToFit(group)
  expect(fallbackGroupRows.map(row => row.text).join(' ')).toMatch(/^Текущая экономика$/i)
  await page.evaluate(() => { document.documentElement.lang = 'ru' })
  await scaleTo(page, 'шапки', 100)
  for (const name of ['Тег', 'Остатки', 'Реклама за период']) {
    await page.getByRole('checkbox', {name, exact: true}).uncheck()
  }
  await settings(page).click()
  await page.setViewportSize(viewport(2560))
  const heading = headingById(page, 'actual:3')
  const rows = await expectTextToFit(heading.getByRole('button', {name: deliveredLabel, exact: true}))
  expect(rows.map(row => row.text)).toEqual([deliveredLabel])
  await attachHeading(info, heading, 'delivery-heading-wide')
})

// allureid: 60f4aa06-b97e-40b0-acbc-c483bf09f583
test('ПЗ04 · ЯМ · Управление под перенесённой подписью', async ({page,browser,baseURL}) => {
  // Given
  const {load} = await widthTable({page,browser,baseURL}, false)
  await page.setViewportSize(mobile)
  await load(5, i => ({delivered: deliveredSamples[i]}))
  const heading = page.getByRole('columnheader', {name: deliveredLabel, exact: true})
  const help = heading.getByRole('button', {name: deliveredLabel, exact: true})
  const sort = heading.getByRole('button', {name: 'Сортировка · ' + deliveredLabel, exact: true})
  const filter = heading.getByRole('button', {name: 'Фильтр · ' + deliveredLabel, exact: true})
  await revealHeading(heading)
  const rows = await expectTextToFit(help)
  const [sortBox, filterBox, headingBox, labelBox] = await Promise.all(
    [sort, filter, heading, help].map(item => item.boundingBox()),
  )
  expect(rows).toHaveLength(2)
  expect(sortBox!.y).toBeGreaterThanOrEqual(labelBox!.y + labelBox!.height - 1)
  expect(filterBox!.y).toBeCloseTo(sortBox!.y, 0)
  expect(filterBox!.x).toBeGreaterThanOrEqual(sortBox!.x + sortBox!.width - 1)
  expect(filterBox!.x + filterBox!.width).toBeLessThanOrEqual(headingBox!.x + headingBox!.width + 1)
  expect(filterBox!.y + filterBox!.height).toBeLessThanOrEqual(headingBox!.y + headingBox!.height + 1)
  await expect(heading).toMatchAriaSnapshot(`
    - columnheader "${deliveredLabel}":
      - button "${deliveredLabel}"
      - button "Сортировка · ${deliveredLabel}"
      - button "Фильтр · ${deliveredLabel}"
  `)

  // When / Then
  const delivered = cellsById(page, 'actual:3')
  const total = totalById(page, 'actual:3')
  await sort.click()
  await expect(heading).toHaveAttribute('aria-sort', 'descending')
  await expect(delivered).toHaveText(['58', '27', '24', '12', '6'])
  await choose(page, deliveredLabel, '12', '24')
  await expect(delivered).toHaveText(['24', '12'])
  await expect(total).toHaveText('36')
  await choose(page, deliveredLabel)
  await expect(total).toHaveText('127')

  await help.focus()
  await page.keyboard.press('Tab')
  await expect(sort).toBeFocused()
  await expect(sort).toHaveCSS('outline-style', 'solid')
  await page.keyboard.press('Enter')
  await expect(heading).toHaveAttribute('aria-sort', 'ascending')
  await expect(delivered).toHaveText(['6', '12', '24', '27', '58'])
  await page.keyboard.press('Tab')
  await expect(filter).toBeFocused()
  await page.keyboard.press('Enter')
  await expect(page.getByText('Отмена', {exact: true})).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(filter).toBeFocused()

  const explanation = heading.getByText('Количество доставленных товаров по датам доставки из отчёта Яндекс Маркета.')
  await help.click()
  await expect(explanation).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(explanation).toBeHidden()
  await help.press('Enter')
  await expect(explanation).toBeVisible()
  await page.keyboard.press('Escape')
  const shortened = page.getByRole('columnheader', {name: 'Сток закончится', exact: true}).getByText('Сток до')
  await expect(shortened).toHaveAttribute('title', 'Сток закончится')
  await settings(page).click()
  await page.getByLabel('Показатели · Тег').click()
  await expect(page.getByRole('checkbox', {name: 'Сток закончится', exact: true})).toBeChecked()
})

async function expectAlignedGrid(page: Page) {
  const table = page.locator('.economics-table table')
  const problems = await table.evaluate(element => {
    const table = element as HTMLTableElement
    const [groups, headings, totals] = table.tHead!.rows
    const errors: string[] = []
    const nested = [...headings.cells]
    let index = 0
    const row = table.tBodies[0].rows[0]
    const sameEdge = (first: Element, second: Element, edge: 'left' | 'right') =>
      Math.abs(first.getBoundingClientRect()[edge] - second.getBoundingClientRect()[edge]) <= 1
    for (const group of groups.cells) {
      const columns = group.rowSpan === 2 ? [group] : nested.splice(0, group.colSpan)
      if (!sameEdge(group, columns[0], 'left') || !sameEdge(group, columns.at(-1)!, 'right')) {
        errors.push('group ' + group.dataset.measureId)
      }
      for (const heading of columns) {
        const total = totals.cells[index]
        const cell = row.cells[index++]
        const id = heading.dataset.measureId
        if (total?.dataset.measureId !== id || !cell ||
            (row.hasAttribute('data-product-key') && cell.dataset.measureId !== id) ||
            [cell, total].some(item => !sameEdge(heading, item, 'left') || !sameEdge(heading, item, 'right'))) {
          errors.push('column ' + id)
        }
      }
    }
    if (row.cells.length !== index || totals.cells.length !== index || nested.length) errors.push('column count')
    return errors
  })
  expect(problems).toEqual([])
  const labels = await textLayout(table.locator('[data-measure-part="label"], .ue1c-header-group'))
  for (const label of labels) expectTextLayoutToFit(label)
}

function holdResponse(page: Page, url: string) {
  let release!: () => void
  const delay = new Promise<void>(resolve => { release = resolve })
  const route = page.route(url, async route => {
    await delay
    await route.fallback()
  }, {times: 1})
  return {route, release}
}

async function checkProgressiveGrid(fixture: WidthFixture, ozon: boolean) {
  // Given
  const {page} = fixture
  const {prepare, firstRows, metrics, code} = await widthTable(fixture, ozon)
  const outlier = 'WWWWWWWWWWWW'
  const turnoverCoverage = ozon ? {
    days: 7, expected_days: 7, complete: true, stale: false, missing_dates: [], partial_dates: [],
  } : undefined
  prepare(101, i => ({code: i === 100 ? outlier : 'U', turnover: 9999999.99, turnoverCoverage, delivered: [6, 12][i] ?? 0}))
  const url = ozon ? ozonPath + '?stock=all&period_days=7' : path + '?period_days=7'
  const period = ozon ? 'Экономика' : 'Экономика за период'
  const movedName = ozon ? 'ROI, %' : 'Маржа, ₽'
  const movedId = ozon ? '6' : 'actual:1'
  const turnoverId = ozon ? '4' : 'actual:0'
  const wrap = page.getByRole('region', {name: 'Прокрутка таблицы товаров'})
  const firstMetric = cellsById(page, ozon ? turnoverId : 'actual:3').first()
  const sum = totalById(page, turnoverId)
  const fullTotal = /1\s009\s999\s998,99/
  const filteredTotal = ozon ? /999\s999\s999/ : /999\s999\s999,00/
  const comment = page.getByRole('columnheader', {name: 'Комментарии', exact: true})
  const resize = comment.getByRole('button', {name: 'Изменить ширину · Комментарии', exact: true})

  for (const width of [390, 2560]) {
    // When
    await page.setViewportSize(viewport(width))
    const loadedRows = holdResponse(page, firstRows)
    const loadedMetrics = holdResponse(page, metrics)
    await Promise.all([loadedRows.route, loadedMetrics.route])
    await page.goto(url)
    await expect(settings(page)).toBeVisible()
    await expect(page.locator('.economics-loading-row').first()).toBeVisible()
    await page.evaluate(() => document.fonts.ready)
    await expectAlignedGrid(page)
    await settings(page).click()
    await page.getByLabel('Показатели · ' + period, {exact: true}).click()
    const group = page.getByRole('group', {name: period, exact: true})
    const checkbox = group.getByRole('checkbox', {name: movedName, exact: true})
    await checkbox.uncheck()
    await expect(headingById(page, movedId)).toHaveCount(0)
    await expectAlignedGrid(page)
    await checkbox.check()
    await expect(headingById(page, movedId)).toBeVisible()
    await expectAlignedGrid(page)
    const moveUp = group.getByRole('button', {name: 'Выше · ' + movedName, exact: true})
    await moveUp.click()
    if (ozon) await moveUp.click()
    const firstHeading = page.locator('.ue1c-subhead-row [data-column-group="actual"]').first()
    await expect(firstHeading).toHaveAttribute('data-measure-id', movedId)
    await expectAlignedGrid(page)
    await scaleTo(page, 'шапки', 150)
    await expectAlignedGrid(page)
    await settings(page).click()

    // Then
    loadedRows.release()
    await expect(page.locator('tbody .ue1c-product-name')).toHaveCount(20)
    await expect(firstMetric.locator('.economics-skeleton')).toBeVisible()
    await expectAlignedGrid(page)
    loadedMetrics.release()
    await expect(firstMetric).toHaveText(ozon ? /9\s999\s999,99/ : '6')
    if (ozon) await expect(firstMetric.getByTitle(/Учтено 7 из 7 дней/)).toBeVisible()
    else await expect(cellsById(page, 'actual:3').nth(1)).toHaveText('12')
    await expect(sum).toHaveText(fullTotal)
    await expect(firstHeading).toHaveAttribute('data-measure-id', movedId)
    await expectAlignedGrid(page)
    const codeWidth = await pixels(code)
    for (let i = 0; i < 5; i++) await page.getByLabel('Следующая страница').click()
    await expect(code).toHaveText(outlier)
    await expectTextToFit(code)
    expect(await pixels(code)).toBeCloseTo(codeWidth, 0)
    await expect(sum).toHaveText(fullTotal)
    await expectAlignedGrid(page)
    await searchBox(page).fill('KEEP')
    await expect(sum).toHaveText(filteredTotal)
    if (width === 390) expect(await pixels(code)).toBeLessThan(codeWidth)
    await expectAlignedGrid(page)
    await searchBox(page).clear()
    await expect(sum).toHaveText(fullTotal)
    expect(await pixels(code)).toBeCloseTo(codeWidth, 0)

    const commentWidth = await pixels(comment)
    await resize.press('ArrowRight')
    expect(await pixels(comment)).toBeCloseTo(commentWidth + 10, 0)
    await page.reload()
    await expect(sum).toHaveText(fullTotal)
    expect(await pixels(comment)).toBeCloseTo(commentWidth + 10, 0)
    await expectAlignedGrid(page)

    if (width === 390) {
      await wrap.evaluate(el => el.scrollTo(0, 0))
      await wrap.hover()
      await page.mouse.wheel(250, 0)
      await expect.poll(() => wrap.evaluate(el => el.scrollLeft)).toBeGreaterThan(0)
      await wrap.focus()
      await wrap.press('End')
      await wrap.press('ArrowRight')
      await expect.poll(() => wrap.evaluate(el => el.scrollLeft)).toBeGreaterThan(250)
      const product = (await page.getByRole('columnheader', {name: 'Товар', exact: true}).boundingBox())!
      expect(product.x).toBeCloseTo((await wrap.boundingBox())!.x, 0)
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390)
      await expectAlignedGrid(page)
      await page.evaluate(key => localStorage.removeItem(key), ozon ? ozonKey : yandexKey)
    } else {
      await settings(page).click()
      const groups = ozon ? ['Тег', 'Остатки', 'Реклама'] : ['Тег', 'Остатки', 'Реклама за период']
      for (const name of groups) await page.getByRole('checkbox', {name, exact: true}).uncheck()
      await settings(page).click()
      expect(await wrap.evaluate(el => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(1)
      expect(Math.abs(await pixels(wrap.locator('table')) - await wrap.evaluate(el => el.clientWidth))).toBeLessThanOrEqual(1)
      await expectAlignedGrid(page)
    }
  }
}

// allureid: 14d3bc29-fe43-43a2-ad06-0904b975d3a1
test('ПЗ05 · ЯМ · Геометрия от шиммеров до данных', async ({page,browser,baseURL}) => {
  await checkProgressiveGrid({page,browser,baseURL}, false)
})

// allureid: 192a4342-28b5-439d-afcd-5379b604cfce
test('ПЗ06 · Ozon · Геометрия от шиммеров до данных', async ({page,browser,baseURL}) => {
  await checkProgressiveGrid({page,browser,baseURL}, true)
})

for (const { ozon, detail } of [
  // allureid: 2dd97a61-2718-425e-9215-4bf80f1e79cf
  { ozon: false, detail: false },
  // allureid: 794533d6-917e-48c5-9010-e28a86f44a3a
  { ozon: true, detail: false },
  // allureid: 9535d580-ca6d-41eb-94ca-aefdc4a85b95
  { ozon: false, detail: true },
  // allureid: 824a572e-838f-4822-a87c-eea773b4f52d
  { ozon: true, detail: true },
]) {
  test(`Размеры панели ${ozon ? 'Ozon' : 'ЯМ'} ${detail ? 'с карточкой' : 'без карточки'}`, async ({ page, browser, baseURL }) => {
    // Given
    if (ozon) {
      await assignToggle(browser, baseURL!, flag, [2])
      await mockOzon(page)
      await page.route(ozonApi + 'ozon?**', route => route.fulfill({ status: 500, json: {} }))
      await page.route(ozonApi + 'ozon/metrics**', route => route.fulfill({ json: {
        products: ozonRows, period_from: '2026-09-27', period_to: '2026-10-03', period_days: 7,
      } }))
      await page.goto(ozonPath)
    } else await openTable(page)
    await expect(page.getByLabel('Начало периода', { exact: true })).toHaveValue('27.09.2026')
    if (detail) await page.locator('tbody .ue1c-product-name').first().click()
    await page.evaluate(() => document.fonts.ready)

    // When
    const sizes = [320, 390, 599, 600, 602, 760, 761, ...(detail ? [1049, 1050, 1051] : []), 1092, 1440]
    for (const width of detail ? sizes.reverse() : sizes) {
      await page.setViewportSize(width === 602 ? { width, height: 1176 }
        : width === 1092 ? { width, height: 941 } : viewport(width))
      const toolbar = page.locator('.economics-toolbar')
      const dimensions = await toolbar.evaluate(el => {
        const controls = el.querySelectorAll('input[type=search],select,.cs-trigger,.ue1c-segments,input[type=text],.ue1c-period-apply,.ue1c-ghost-button')
        const boxes = Array.from(controls, control => control.getBoundingClientRect())
        const bounds = el.getBoundingClientRect()
        const rows = [...new Set(boxes.map(box => Math.round(box.y)))]
        return {
          heights: [...new Set(boxes.map(box => box.height))],
          rows: boxes.map(box => rows.indexOf(Math.round(box.y))),
          overflow: document.documentElement.scrollWidth - innerWidth,
          clipped: Array.from(el.querySelectorAll('input[type=text]'))
            .filter(input => input.scrollWidth > input.clientWidth)
            .map(input => [input.scrollWidth, input.clientWidth, getComputedStyle(input).padding]),
          outOfBounds: boxes.some(box => box.x < bounds.x - 1 || box.right > bounds.right + 1),
          overlaps: boxes.some((box, index) => boxes.slice(index + 1).some(next =>
            box.right > next.left + 1 && next.right > box.left + 1 && box.bottom > next.top + 1 && next.bottom > box.top + 1)),
          gaps: [getComputedStyle(el).gap, getComputedStyle(el.querySelector('.ue1c-period-range')!).gap],
        }
      })

      // Then
      expect(dimensions.heights, String(width)).toEqual([22])
      expect(dimensions.overflow).toBe(0)
      expect(dimensions.clipped, String(width)).toEqual([])
      expect(dimensions.gaps, String(width)).toEqual(['3px', '2px'])
      if (!detail && width >= 1092) expect(new Set(dimensions.rows).size).toBe(1)
      if (width <= 760) {
        expect(dimensions.rows, String(width)).toEqual(width < 600 ? [0, 0, 1, 1, 2, 2, 2, 2] : [0, 0, 1, 1, 1, 1, 1, 1])
        expect(dimensions.outOfBounds, String(width)).toBe(false)
        expect(dimensions.overlaps, String(width)).toBe(false)
      }
      if (detail) {
        await toolbar.getByRole('searchbox').focus()
        const focusOrder = [
          'Магазин', ...(ozon ? ['Фильтр товаров'] : ['Все', 'Товары в минус', 'Новинки']),
          'Период экономики', 'Начало периода', 'Открыть календарь: Начало периода',
          'Конец периода', 'Открыть календарь: Конец периода', 'Применить', 'Колонки',
        ]
        for (const name of focusOrder) {
          await page.keyboard.press('Tab')
          await expect(toolbar.locator(':focus')).toHaveAccessibleName(name)
          await expect(toolbar.locator(':focus')).toBeInViewport()
        }
        const period = toolbar.getByRole('combobox', { name: 'Период экономики' })
        await period.click()
        await expect(page.getByRole('option', { name: '7 дней', selected: true })).toBeVisible()
        await period.press('Escape')
        for (const button of await toolbar.getByRole('button', { name: /Открыть календарь/ }).all())
          await button.click({ trial: true, timeout: 3000 })
        const columns = toolbar.getByRole('button', { name: 'Колонки' })
        await columns.click({ timeout: 2000 })
        await toolbar.locator('.ue1c-column-panel input[type=checkbox]:enabled').last().click({ trial: true, timeout: 3000 })
        await columns.click()
        const drawer = page.locator('.ue1c-drawer')
        await expect(drawer).toBeVisible()
        if (width <= 1050) {
          const box = (await toolbar.boundingBox())!
          expect((await drawer.boundingBox())!.y).toBeGreaterThanOrEqual(box.y + box.height)
        } else if (width === 1051) {
          const box = (await toolbar.boundingBox())!
          const drawerBox = (await drawer.boundingBox())!
          expect(drawerBox.x).toBeGreaterThanOrEqual(box.x + box.width - 1)
          expect(drawerBox.y).toBeLessThan(box.y + box.height)
        }
      }
    }
    if (detail) {
      await page.locator('.ue1c-drawer .ue1c-close').click({ timeout: 3000 })
      await expect(page.locator('.ue1c-drawer')).toBeHidden()
    }
  })
}

async function periodTable(page: Page, ozon: boolean, initial: string, hold?: Promise<void>) {
  if (ozon) {
    await mockOzon(page)
    await page.route(ozonApi + 'ozon/table-version**', route => route.fulfill({ json: {} }))
    await page.route(ozonApi + 'ozon/table-events**', route => route.fulfill({ status: 204 }))
  } else await mockTable(page)
  const queries: string[] = []
  const endpoint = ozon ? ozonApi + 'ozon/metrics' : turnoverApi
  const handlers = ozon ? [endpoint] : [endpoint, api + '/calculations']
  for (const resource of handlers) {
    let reading = 0
    await page.route(resource + '**', async route => {
      const params = new URL(route.request().url()).searchParams
      reading++
      if (resource === endpoint) {
        params.delete('scope')
        queries.push(params.toString())
      }
      if (hold && params.has('date_from')) await hold
      const days = Number(params.get('period_days') ?? 7)
      if (params.has('date_from') && !params.has('date_to')) {
        await route.fulfill({ status: 422, json: { error: 'Укажите обе даты', detail: 'Укажите обе даты' } })
        return
      }
      const firstCustom = reading === 1 && params.has('date_from')
      const from = firstCustom ? '2026-12-02' : params.get('date_from') ?? (days === 30 ? '2026-11-18' : days === 14 ? '2026-12-04' : '2026-12-11')
      const to = params.get('date_to') ?? '2026-12-17'
      const turnover = (1 + (Date.parse(to) - Date.parse(from)) / 86400000) * 100
      const version = route.request().headers()['x-ozon-report-version']
      const row = { ...ozonRows[0], economics_7d: { turnover: version ? 710 : turnover } }
      await route.fulfill({ json: {
        ...turnoverJson([row], params), products: [row], calculations: [row], period_from: from, period_to: to,
        publication: version ? { version } : undefined, period_days: turnover / 100, period_mode: params.has('date_from') ? 'custom' : 'preset', last_complete_day: '2026-12-17',
      } })
    })
  }
  await page.goto((ozon ? ozonPath : path) + initial)
  const start = page.getByLabel('Начало периода', { exact: true })
  const end = page.getByLabel('Конец периода', { exact: true })
  if (!initial.includes('date_from')) await expect(end).toHaveValue('17.12.2026')
  return { queries, start, end, period: page.getByRole('combobox', { name: 'Период экономики' }) }
}

for (const ozon of [
  // allureid: 5c85ae6d-9de6-4719-8a11-9bf370954877
  false,
  // allureid: 5a3a3b4d-715f-4e0a-8133-8e539cc5e003
  true,
]) {
  test(`Ввод и выбор периода · ${ozon ? 'Ozon' : 'ЯМ'}`, async ({ page, browser, baseURL }) => {
    // Given
    await page.setViewportSize({ width: 1092, height: 941 })
    if (ozon) await assignToggle(browser, baseURL!, flag, [2])
    const { queries, start, end, period } = await periodTable(page, ozon, '')
    const apply = page.getByRole('button', { name: 'Применить', exact: true })
    await expect(apply).toBeEnabled()
    const activeBackground = await apply.evaluate(async button => {
      await Promise.all(button.getAnimations().map(animation => animation.finished))
      return getComputedStyle(button).backgroundColor
    })

    // When
    await start.clear()
    await start.pressSequentially('32')
    await expect(start).toHaveValue('3')
    await expect(page.getByText('День должен быть от 01 до 31.')).toBeVisible()
    await start.clear()
    await start.pressSequentially('00')
    await expect(start).toHaveValue('0')
    await start.clear()
    await start.pressSequentially('01')
    await expect(start).toHaveValue('01.')
    await start.pressSequentially('13')
    await expect(start).toHaveValue('01.1')
    await expect(page.getByText('Месяц должен быть от 01 до 12.')).toBeVisible()
    await start.pressSequentially('x')
    await expect(start).toHaveValue('01.1')
    await expect(apply).toBeDisabled()
    await expect(apply).not.toHaveCSS('background-color', activeBackground)
    await start.press('Enter')
    expect(queries).toHaveLength(1)
    await start.pressSequentially('22026')
    await expect(start).toHaveValue('01.12.2026')
    await start.evaluate((input: HTMLInputElement) => input.setSelectionRange(3, 3))
    await start.press('Backspace')
    await expect(start).toHaveValue('0.12.2026')
    await start.pressSequentially('1')
    await expect(start).toHaveValue('01.12.2026')
    await start.evaluate((input: HTMLInputElement) => input.setSelectionRange(2, 2))
    await start.press('Delete')
    await expect(start).toHaveValue('01.2.2026')
    await start.pressSequentially('1')
    await expect(start).toHaveValue('01.12.2026')
    await start.evaluate((input: HTMLInputElement) => input.setSelectionRange(3, 5))
    await start.press('Delete')
    await expect(start).toHaveValue('01..2026')
    await start.pressSequentially('12')
    await expect(start).toHaveValue('01.12.2026')

    for (const [clipboard, expected] of [['03122026', '03.12.2026'], ['04.12.2026', '04.12.2026'], ['04.13.2026', '04.12.2026']]) {
      await end.selectText()
      await end.evaluate((input, value) => {
        const clipboardData = new DataTransfer()
        clipboardData.setData('text/plain', value)
        input.dispatchEvent(new ClipboardEvent('paste', { clipboardData, bubbles: true, cancelable: true }))
      }, clipboard)
      await expect(end).toHaveValue(expected)
    }
    await start.fill('31.02.2026')
    await expect(apply).toBeDisabled()
    await start.fill('01.12.2026')
    await expect(apply).toHaveCSS('background-color', activeBackground)
    await apply.click()
    await expect(page).toHaveURL(/date_from=2026-12-01&date_to=2026-12-04/)
    await expect.poll(() => queries.at(-1)).toBe('date_from=2026-12-01&date_to=2026-12-04' + (ozon ? '&stock=in_stock' : ''))

    // Then
    await period.press('Enter')
    await expect(page.getByRole('option', { name: 'Свои даты', selected: true })).toBeVisible()
    await period.press('ArrowUp')
    await period.press('Escape')
    await expect(page.getByRole('listbox')).toBeHidden()
    await expect(period).toBeFocused()
    await period.press('Space')
    await period.press('ArrowUp')
    await period.press('ArrowUp')
    await period.press('Enter')
    await expect(period).toHaveText('14 дней')
    await expect.poll(() => queries.at(-1)).toBe('period_days=14' + (ozon ? '&stock=in_stock' : ''))
    await page.setViewportSize({ width: 390, height: 844 })
    await period.click()
    await expect(page.getByRole('option', { name: '14 дней', selected: true })).toBeInViewport()
    await page.getByRole('searchbox').click()
    await expect(page.getByRole('listbox')).toBeHidden()
  })
}

for (const ozon of [
  // allureid: 6fc4ac69-296e-4b07-b0a1-3a9a35b00bcd
  false,
  // allureid: c24afce4-1a45-4f22-9d4e-717645ca6e35
  true,
]) {
  test(`Календарь и Enter · ${ozon ? 'Ozon' : 'ЯМ'}`, async ({ page, browser, baseURL }) => {
    // Given
    if (ozon) await assignToggle(browser, baseURL!, flag, [2])
    const { queries, start, end, period } = await periodTable(page, ozon, '')
    const initial = page.url()

    // When
    await page.getByRole('button', { name: 'Открыть календарь: Конец периода' }).press('Enter')
    await page.keyboard.press('Escape')
    await page.locator('.report-date input[type=date]').last().fill('2026-12-15', { force: true })
    await expect(end).toHaveValue('15.12.2026')
    await expect(start).toHaveValue('11.12.2026')
    await expect(period).toHaveText('Свои даты')
    expect(page.url()).toBe(initial)
    expect(queries).toHaveLength(1)
    await end.press('Enter')

    // Then
    await expect(page).toHaveURL(/\?date_from=2026-12-11&date_to=2026-12-15$/)
    await expect.poll(() => queries).toEqual(['period_days=7', 'date_from=2026-12-11&date_to=2026-12-15']
      .map(query => query + (ozon ? '&stock=in_stock' : '')))
    await expect(page.locator('tbody')).toContainText('500')
  })
}

// allureid: 203a4776-87c6-43a2-abc4-6b0f86c03920
test('Ozon сохраняет stock и повторяющиеся параметры в истории периода', async ({ page, browser, baseURL }) => {
  // Given
  await assignToggle(browser, baseURL!, flag, [2])
  const { queries, start, end } = await periodTable(page, true, '?period_days=14&tag=a%2Bb&tag=#details')
  await page.getByLabel('Фильтр товаров').selectOption('all')
  await expect(start).toHaveValue('04.12.2026')

  // When
  await start.fill('01.12.2026')
  await end.fill('03.12.2026')
  await end.press('Enter')
  await expect(page.locator('tbody')).toContainText('300')
  await choosePeriod(page, '30')
  await expect(start).toHaveValue('18.11.2026')
  await page.goBack()

  // Then
  await expect(start).toHaveValue('01.12.2026')
  await expect(end).toHaveValue('03.12.2026')
  await expect(page).toHaveURL(/tag=a%2Bb&tag=&date_from=2026-12-01&date_to=2026-12-03#details$/)
  await page.goForward()
  await expect(start).toHaveValue('18.11.2026')
  await expect(end).toHaveValue('17.12.2026')
  await expect(page).toHaveURL(/tag=a%2Bb&tag=&period_days=30#details$/)
  expect(queries.slice(-4)).toEqual([
    'date_from=2026-12-01&date_to=2026-12-03&stock=all', 'period_days=30&stock=all',
    'date_from=2026-12-01&date_to=2026-12-03&stock=all', 'period_days=30&stock=all',
  ])
})

for (const ozon of [
  // allureid: 50a65dd2-f2dc-4e96-b02a-b670e5f61f13
  false,
  // allureid: 9aab63a0-227b-4b6e-92b0-ebe45fac17dd
  true,
]) {
  test(`Повтор во время загрузки диапазона · ${ozon ? 'Ozon' : 'ЯМ'}`, async ({ page, browser, baseURL }) => {
    // Given
    if (ozon) await assignToggle(browser, baseURL!, flag, [2])
    let release!: () => void
    const hold = new Promise<void>(resolve => { release = resolve })
    const { queries, start, end } = await periodTable(page, ozon, '', hold)
    const apply = page.getByRole('button', { name: 'Применить', exact: true })
    await start.fill('01.12.2026')
    await end.fill('03.12.2026')
    const length = await page.evaluate(() => history.length)

    // When
    await apply.click()
    await expect(apply).toBeDisabled()
    await end.press('Enter')
    await apply.evaluate(button => (button as HTMLButtonElement).click())
    release()

    // Then
    await expect(page.locator('tbody')).toContainText('300')
    expect(await page.evaluate(() => history.length)).toBe(length + 1)
    expect(queries).toHaveLength(2)
    await end.fill('04.12.2026')
    await apply.click()
    await expect(page.locator('tbody')).toContainText('400')
    expect(queries).toHaveLength(3)
  })
}

for (const ozon of [
  // allureid: 3dcbebcd-d4bc-433a-b8e8-d4808d961050
  false,
  // allureid: 02ae6a82-fbb4-46a0-9716-9146dfdd1277
  true,
]) {
  test(`Пресет заменяет черновик · ${ozon ? 'Ozon' : 'ЯМ'}`, async ({ page, browser, baseURL }) => {
    // Given
    if (ozon) await assignToggle(browser, baseURL!, flag, [2])
    const { queries, start, end } = await periodTable(page, ozon, '')

    // When
    for (const [days, draft, expected] of [['14', '09.12.2026', '04.12.2026'], ['30', '02.12.2026', '18.11.2026']]) {
      await start.fill(draft)
      await choosePeriod(page, days)

      // Then
      await expect(start).toHaveValue(expected)
      await expect(end).toHaveValue('17.12.2026')
      expect(new URL(page.url()).search).toBe('?period_days=' + days)
    }
    expect(queries).toEqual(['7', '14', '30'].map(days => 'period_days=' + days + (ozon ? '&stock=in_stock' : '')))
  })
}

// allureid: 1a2deed6-2962-4195-8c9f-a31d8c27be1e
test('Ozon сохраняет введённое начало при обновлении снимка', async ({ page, browser, baseURL }) => {
  // Given
  await assignToggle(browser, baseURL!, flag, [2])
  const { queries, start, end, period } = await periodTable(page, true, '')
  await start.fill('09.12.2026')

  // When
  await page.route(ozonApi + 'ozon/table-version**', route => route.fulfill({ json: { version: 'next' } }))
  await page.evaluate(() => window.dispatchEvent(new Event('online')))

  // Then
  await expect(page.locator('tbody')).toContainText('710')
  await expect(start).toHaveValue('09.12.2026')
  await expect(end).toHaveValue('17.12.2026')
  await expect(period).toHaveText('Свои даты')
  expect(new URL(page.url()).search).toBe('')
  await page.getByRole('button', { name: 'Применить', exact: true }).click()
  await expect.poll(() => queries.at(-1)).toBe('date_from=2026-12-09&date_to=2026-12-17&stock=in_stock')
})

for (const { ozon, incomplete } of [
  // allureid: e8309c59-e459-401c-95b4-da4a2a9e79af
  { ozon: false, incomplete: false },
  // allureid: afa75167-1ba5-43ae-ba22-b1a1f0e306d4
  { ozon: true, incomplete: false },
  // allureid: 01bf7419-0286-4d63-82a2-ecead2a7298a
  { ozon: false, incomplete: true },
  // allureid: 79ec0881-9545-419f-98d3-4f2d7b17c8bd
  { ozon: true, incomplete: true },
]) {
  test(`Прямая ссылка · ${ozon ? 'Ozon' : 'ЯМ'} · ${incomplete ? 'без конца' : 'обновление'}`, async ({ page, browser, baseURL }) => {
    // Given
    if (ozon) await assignToggle(browser, baseURL!, flag, [2])
    let release!: () => void
    const hold = new Promise<void>(resolve => { release = resolve })
    const pair = '?date_from=2026-12-01&date_to=2026-12-03'
    const initial = incomplete ? '?date_from=2026-12-01' : pair
    const { queries, start, end } = await periodTable(page, ozon, initial, hold)
    await expect(start).toHaveValue('01.12.2026')
    await expect(end).toHaveValue(incomplete ? '' : '03.12.2026')
    await expect.poll(() => queries[0]).toBe(initial.slice(1) + (ozon ? '&stock=in_stock' : ''))

    // When
    release()
    if (incomplete) {
      await expect(page.getByRole('button', { name: /Повторить/ }).first()).toBeVisible()
      await page.goto((ozon ? ozonPath : path) + pair)
    } else {
      await expect(start).toHaveValue('02.12.2026')
      await page.reload()
    }

    // Then
    await expect(page.locator('tbody')).toContainText('300')
    await expect(start).toHaveValue('01.12.2026')
    await expect(end).toHaveValue('03.12.2026')
    expect(queries.at(-1)).toBe(pair.slice(1) + (ozon ? '&stock=in_stock' : ''))
  })
}

// allureid: 9bb6479c-6c4d-45d1-a6c4-08818d3c7d98
test('Ozon сохраняет 30 дней в таблице и карточке после позднего ответа', async ({ page, browser, baseURL }) => {
  // Given
  await assignToggle(browser, baseURL!, flag, [2])
  const { start, end } = await periodTable(page, true, '')
  let release!: () => void
  const hold = new Promise<void>(resolve => { release = resolve })
  const addressed: string[] = []
  await page.route(ozonApi + 'ozon?**', async route => {
    const params = new URL(route.request().url()).searchParams
    addressed.push(params.toString())
    if (params.get('period_days') === '14') await hold
    await route.fulfill({ json: { product: { ...ozonRows[0], price: {
      base_price: { amount: 1000 }, seller_price: { amount: 900 }, black_price: { amount: 810 }, green_price: { amount: 729 },
    }, details: {}, commission: {}, logistics: { snapshot: null }, storage: { snapshot: null } } } })
  })
  await page.route(ozonApi + 'ozon/metrics?period_days=14**', async route => {
    await hold
    await route.fallback()
  })
  await page.locator('tbody .ue1c-product-name').first().click()
  const drawer = page.locator('.ozon-drawer')
  await expect(drawer.locator('.ue1c-calculator').first()).toBeVisible()

  // When
  await choosePeriod(page, '14')
  await expect.poll(() => addressed.at(-1)).toContain('period_days=14')
  await choosePeriod(page, '30')
  await expect(start).toHaveValue('18.11.2026')
  await expect(drawer.locator('.ue1c-calculator').first()).toBeVisible()
  release()

  // Then
  await expect(end).toHaveValue('17.12.2026')
  await expect(page.locator('tbody')).toContainText(/3\s?000/)
  await expect(drawer.locator('.ue1c-drawer-head')).toContainText('north')
  expect(Object.fromEntries(new URLSearchParams(addressed.at(-1)))).toEqual({
    period_days: '30', stock: 'all', store: 'north', article: 'SKU-01',
  })
})


async function openYandexComments(page: Page) {
  await mockTable(page)
  const requests: { method: string; body?: { store_slug: string; article: string; text: string } }[] = []
  let release!: () => void
  const saving = new Promise<void>(resolve => { release = resolve })
  await page.route(yandexComments, async route => {
    const request = route.request()
    const method = request.method()
    const body = method === 'PUT' ? request.postDataJSON() : undefined
    requests.push({ method, body })
    if (method === 'PUT') {
      await saving
      return route.fulfill({ json: body })
    }
    return route.fulfill({ json: { comments: [
      { store_slug: 'north', article: 'SKU-01', text: 'План' },
      { store_slug: 'south', article: 'SKU-01', text: 'Юг' },
    ] } })
  })
  await page.goto(path)
  const field = page.getByRole('textbox', { name: 'Комментарий к товару ' + title })
  await expect(field).toHaveValue('План')
  return { field, requests, release }
}

const commentPayload = (text: string) => ({ method: 'PUT', body: { store_slug: 'north', article: 'SKU-01', text } })

// allureid: 0d15f789-ea0b-4be7-a9cc-81608196ec2c
test('F04 · наведение, фокус и набор комментария не отправляют запрос', async ({page}) => {
  // Given
  const { field, requests } = await openYandexComments(page)

  // When
  await field.hover()
  await field.focus()
  await field.fill('Черновик')

  // Then
  await expect(field).toBeFocused()
  await expect(field).toHaveValue('Черновик')
  expect(requests.map(request => request.method)).toEqual(['GET'])
})

// allureid: 89e2ceae-0ecd-403e-a316-a285d9dc56a3
test('F05 · клик вне поля нормализует черновик и сохраняет его один раз', async ({page}) => {
  // Given
  const { field, requests, release } = await openYandexComments(page)

  // When
  await field.fill('  План  закупки   ')
  expect(requests).toHaveLength(1)
  await page.getByRole('searchbox').click()

  // Then
  await expect.poll(() => requests.slice(1)).toEqual([commentPayload('План  закупки')])
  await expect(page.getByLabel('Сохраняем комментарий')).toBeVisible()
  await expect(page.getByText('Комментарий сохранён', { exact: true })).toHaveCount(0)
  release()
  await expect(field).toHaveValue('План  закупки')
  await expect(field).toBeEnabled()
  await expect(page.getByText('Комментарий сохранён', { exact: true })).toBeVisible()
  await expect(page.getByLabel('Сохраняем комментарий')).toHaveCount(0)
})

// allureid: ea317c74-121b-4d37-9c2b-a7cd08e7c2b1
test('F06 · Enter снимает фокус и сохраняет комментарий один раз', async ({page}) => {
  // Given
  const { field, requests, release } = await openYandexComments(page)
  await field.fill('Новый план')
  expect(requests).toHaveLength(1)

  // When
  await field.press('Enter')
  await page.getByRole('searchbox').click()

  // Then
  await expect(field).not.toBeFocused()
  await expect.poll(() => requests.slice(1)).toEqual([commentPayload('Новый план')])
  await expect(page.getByLabel('Сохраняем комментарий')).toBeVisible()
  release()
  await expect(field).toBeEnabled()
  await expect(field).toHaveValue('Новый план')
  expect(requests.slice(1)).toEqual([commentPayload('Новый план')])
})

// allureid: f5a2976e-81ac-49b7-b8a5-c7bf1351618b
test('F07 · Shift+Enter добавляет строку, Tab сохраняет комментарий', async ({page}) => {
  // Given
  const { field, requests, release } = await openYandexComments(page)
  await field.focus()
  await field.press('End')

  // When
  await field.press('Shift+Enter')
  await field.press('End')
  await page.keyboard.insertText('Вторая строка')
  await expect(field).toBeFocused()
  await expect(field).toHaveValue('План\nВторая строка')
  expect(requests).toHaveLength(1)
  await field.press('Tab')

  // Then
  await expect.poll(() => requests.slice(1)).toEqual([commentPayload('План\nВторая строка')])
  release()
  await expect(field).toBeEnabled()
})

// allureid: 6d8c945e-481e-40ac-91ef-2d43b90d240a
test('F08 · редактор и PUT соблюдают лимит в 480 символов', async ({page}) => {
  // Given
  const { field, requests, release } = await openYandexComments(page)

  // When
  await field.fill('a'.repeat(481))
  await expect(field).toHaveValue('a'.repeat(480))
  expect(requests).toHaveLength(1)
  await field.press('Tab')

  // Then
  await expect.poll(() => requests.slice(1)).toEqual([commentPayload('a'.repeat(480))])
  release()
  await expect(field).toBeEnabled()
})


// allureid: 39648200-65d3-4a54-bb72-969bfe8559b4
test('F18а · клик без изменений не отправляет запрос', async ({page}) => {
  // Given
  const { field, requests } = await openYandexComments(page)
  await field.focus()

  // When
  await page.getByRole('searchbox').click()

  // Then
  await expect(field).not.toBeFocused()
  await expect(field).toHaveValue('План')
  expect(requests.map(request => request.method)).toEqual(['GET'])
})


// allureid: 0c348a55-7869-4d69-b4dc-8321ee2f4d93
test('F18б · Enter без изменений не отправляет запрос', async ({page}) => {
  // Given
  const { field, requests } = await openYandexComments(page)
  await field.focus()

  // When
  await field.press('Enter')

  // Then
  await expect(field).not.toBeFocused()
  await expect(field).toHaveValue('План')
  expect(requests.map(request => request.method)).toEqual(['GET'])
})


// allureid: 2a9e66c1-b6e2-430a-872f-ea6835e8b57e
test('F19а · клик после пробела по краю не отправляет запрос', async ({page}) => {
  // Given
  const { field, requests } = await openYandexComments(page)
  await field.fill(' План ')

  // When
  await page.getByRole('searchbox').click()

  // Then
  await expect(field).not.toBeFocused()
  await expect(field).toHaveValue('План')
  expect(requests.map(request => request.method)).toEqual(['GET'])
})


// allureid: 2d0b6555-3eba-4a84-9e10-67ebfe4484c5
test('F19б · Enter после пробела по краю не отправляет запрос', async ({page}) => {
  // Given
  const { field, requests } = await openYandexComments(page)
  await field.fill(' План ')

  // When
  await field.press('Enter')

  // Then
  await expect(field).not.toBeFocused()
  await expect(field).toHaveValue('План')
  expect(requests.map(request => request.method)).toEqual(['GET'])
})

test.describe('Шторка ЯМ', () => {
  test.use({ viewport: viewport(1440), hasTouch: true })
  const key = 'checkstock.yandex.unitEconomics.drawerWidth.v1'
  const drawer = (page: Page) => page.locator('.ue1c-drawer')
  const handle = (page: Page) => drawer(page).getByRole('separator', { name: /ширина/i })
  const mode = (page: Page) => drawer(page).getByRole('switch')
  const calculator = (page: Page) => drawer(page).locator('.ym-economics')
  const area = (page: Page) => page.locator('.is-yandex-economics.ue1c-page')
  const opener = (page: Page, index = 0) => page.locator('tbody .ue1c-product-name').nth(index)
  const box = async (item: Locator) => (await item.boundingBox())!
  const stored = (page: Page) => page.evaluate(k => localStorage.getItem(k), key)
  const width = (page: Page) => area(page).evaluate(el => el.clientWidth)
  const reserve = (page: Page) => area(page).evaluate(el => parseFloat(getComputedStyle(el).paddingRight))
  const messages = ['А'.repeat(149) + '1', 'Б'.repeat(149) + '2']

  async function prepare(page: Page, initial?: string, long = false, hold?: Promise<void>) {
    if (initial) await page.addInitScript(([k, value]) => {
      if (!sessionStorage.getItem(k)) {
        localStorage.setItem(k, value)
        sessionStorage.setItem(k, '1')
      }
    }, [key, initial])
    await mockTable(page)
    if (long) await page.route(catalogApi, route => route.fulfill({ json: {
      products: [{ ...products[0], name: 'Я'.repeat(120) }, ...products.slice(1)],
    } }))
    await page.route(api + '/calculations**', async route => {
      const params = new URL(route.request().url()).searchParams
      if (!params.has('article')) return route.fallback()
      if (hold) await hold
      const prices = { seller_price: long ? 12345678.9 : 1000, buyer_price: 870, pay_price: 820 }
      await route.fulfill({ json: { period_days: 7, period_from: '2026-09-27', period_to: '2026-10-03',
        period_mode: 'preset', calculations: [{ article: params.get('article'), store_slug: params.get('store'),
          price_check: { ...prices, spp_percent: 13, pay_discount_percent: 5.75 },
          advertising: { sales_drr: 8, sales_spend: 350, impressions_drr: 6, impression_spend: 120, per_delivery: 42 },
          ym_economics: { scheme: 'FBS', history: [
              ...[27, 28, 29, 30].map(day => ({ ...history[0], day: '2026-09-' + day })), ...history,
            ],
            values: { ...values, ...prices, fulfillment_cost: 0, acquiring_percent: 12.75 },
            result: long ? { margin: -123456.78, messages } : { margin: 13, roi: 71, margin_percent: 1.3 },
          } }] } })
    })
    await page.goto(path + '?period_days=7')
    await expect(page.getByText('Итого · 101')).toBeVisible()
    await expect(page.locator('tbody .economics-skeleton')).toHaveCount(0)
    await page.evaluate(() => document.fonts.ready)
    const calls: string[] = []
    page.on('request', request => {
      if (['xhr', 'fetch'].includes(request.resourceType())) calls.push(request.method() + ' ' + request.url())
    })
    await opener(page).click()
    if (!hold) await expect(mode(page)).toHaveCount(1)
    return calls
  }

  // allureid: 12ce8487-7384-4c66-9c95-d9674df9788c
  test('Масштаб калькулятора меняет всю карточку и сохраняется после перезагрузки', async ({page}) => {
    // Given
    await prepare(page)
    const toggle = page.getByRole('button', {name: 'Колонки', exact: true})
    const percent = page.getByLabel('Масштаб калькулятора в процентах')
    const field = calculator(page).locator('input[inputmode="decimal"]').first()
    const original = await box(field)
    const chartIcon = drawer(page).locator('[data-block="chart"] .ym-icon').first()
    const icon = await box(chartIcon)
    const panel = await box(drawer(page))
    // When
    await toggle.click()
    await expect(percent).toHaveValue('100')
    await percent.fill('120')
    await percent.press('Enter')
    // Then
    await expect.poll(async () => (await box(field)).height).toBeCloseTo(original.height * 1.2, 0)
    await expect.poll(async () => (await box(chartIcon)).height).toBeCloseTo(icon.height * 1.2, 0)
    await expect(drawer(page).locator('.ue1c-drawer-tabs')).toHaveCSS('zoom', '1.2')
    expect((await box(drawer(page))).width).toBe(panel.width)
    await expect(page.getByLabel('Масштаб таблицы в процентах')).toHaveValue('100')
    await expect(page.getByLabel('Масштаб шапки в процентах')).toHaveValue('100')
    await page.reload()
    await opener(page).click()
    await toggle.click()
    await expect(percent).toHaveValue('120')
    await expect.poll(async () => (await box(field)).height).toBeCloseTo(original.height * 1.2, 0)
    for (const [limit, action] of [[50, 'Уменьшить'], [200, 'Увеличить']] as const) {
      await percent.fill(String(limit))
      await percent.press('Enter')
      await expect(percent).toHaveValue(String(limit))
      await expect(page.getByRole('button', {name: action + ' масштаб калькулятора'})).toBeDisabled()
      await expect(drawer(page).locator('.ue1c-drawer-tabs')).toHaveCSS('zoom', String(limit / 100))
      expect((await box(drawer(page))).width).toBe(panel.width)
      await expect(page.getByLabel('Масштаб таблицы в процентах')).toHaveValue('100')
      await expect(page.getByLabel('Масштаб шапки в процентах')).toHaveValue('100')
    }
  })

  async function size(page: Page, expected: number) {
    await expect.poll(async () => (await box(drawer(page)))?.width).toBeCloseTo(expected, 1)
    expect(await reserve(page)).toBeCloseTo(expected, 1)
    const bounds = await box(area(page))
    const panel = await box(drawer(page))
    expect(panel.x + panel.width).toBeCloseTo(bounds.x + bounds.width, 1)
  }

  async function start(page: Page) {
    const rect = await box(handle(page))
    const x = Math.round(rect.x + rect.width / 2)
    const y = Math.round(rect.y + rect.height / 2)
    await page.mouse.move(x, y)
    await page.mouse.down()
    return { x, y }
  }

  async function drag(page: Page, delta: number) {
    const { x, y } = await start(page)
    await page.mouse.move(x - delta, y + 50)
    await page.mouse.up()
  }

  async function controls(page: Page) {
    for (const control of [page.getByRole('searchbox'), page.getByLabel('Начало периода', { exact: true }),
      page.getByLabel('Конец периода', { exact: true }), opener(page, 1), drawer(page).getByLabel('Закрыть')])
      await control.click({ trial: true, timeout: 3000 })
  }

  // allureid: 40898617-d113-4d01-a428-f22c2f961983
  test('просмотр без операций и лишних чтений', async ({ page }) => {
    // Given
    const calls = await prepare(page)
    const calc = calculator(page)
    // When
    await expect(calc).toContainText(/режим просмотра/i)
    for (const name of ['Справка', 'Сбросить', 'Пересчитать', 'Цена без убытка', 'Сохранить цену', 'Подобрать', 'Журнал изменения цен']) {
      const action = calc.getByRole('button', { name })
      await expect(action).toBeDisabled()
      await action.evaluate((el: HTMLButtonElement) => el.click())
    }
    await expect(calc.getByRole('combobox')).toBeDisabled()
    await expect(calc.locator('option')).toHaveText(['ROI, %', 'Маржа, ₽', 'Маржинальность, %'])
    await expect(calc.getByLabel('Целевое значение')).toBeDisabled()
    await calc.getByLabel('Цена без СПП').press('1')
    await mode(page).press('Space')
    const cost = calc.getByLabel('Комиссия компании, сумма')
    await cost.focus()
    const focus = await cost.evaluate(el => {
      const css = getComputedStyle(el)
      return { width: parseFloat(css.outlineWidth), offset: parseFloat(css.outlineOffset), shadow: css.boxShadow }
    })
    expect(focus.width).toBeGreaterThan(0)
    expect(focus.offset + focus.width).toBeLessThanOrEqual(0)
    expect(focus.shadow).toBe('none')
    await drag(page, 80)
    // Then
    await expect(calc.locator('input:enabled:not([readonly]):not([type=checkbox])')).toHaveCount(0)
    await expect(calc.getByLabel('Цена без СПП')).toHaveValue('1 000')
    await expect(calc).toContainText(/13,00\s₽/)
    await expect(calc).toContainText('71%')
    await expect(calc).toContainText('1,3%')
    await expect(calc.getByLabel('Скидка СПП')).toHaveValue('13')
    await expect(calc.getByLabel('Скидка Пэй')).toHaveValue('5,75')
    for (const [name, rate, cost] of [['Буст продаж', '8%', '350,00'], ['Буст показов', '6%', '120,00']]) {
      const channel = calc.getByText(name, { exact: true }).locator('..')
      await expect(channel).toContainText(rate)
      await expect(channel).toContainText(cost)
      await expect(channel.getByRole('cell').nth(1)).toHaveText('—')
    }
    await expect(calc.getByText('Все каналы').locator('..')).toContainText('42,00')
    await expect(page.getByRole('dialog')).toHaveCount(0)
    expect(calls).toEqual(['GET ' + api + '/calculations?period_days=7&store=north&article=SKU-01'])
  })

  // allureid: e4c31741-da99-4051-87dd-82cd686053ae
  test('мышь, пределы и отпускание за ручкой', async ({ page }) => {
    // Given
    await prepare(page)
    await size(page, 550)
    const max = await width(page) - 420
    // When
    const { x, y } = await start(page)
    await page.mouse.move(x - 150, y)
    await size(page, 700)
    await page.mouse.move(10, y)
    await size(page, max)
    expect(await stored(page)).toBeNull()
    await page.mouse.up()
    await page.mouse.move(x, y)
    // Then
    await size(page, max)
    expect(await stored(page)).toBe(String(max))
    await controls(page)
    await drag(page, -max + 200)
    await size(page, 360)
    expect(await stored(page)).toBe('360')
    await page.keyboard.press('Escape')
    await expect.poll(() => reserve(page)).toBe(0)
  })

  // allureid: 6760cdac-3318-4025-b185-b989a66322a1
  test('касание меняет ширину и не мешает прокрутке', async ({ page }) => {
    // Given
    await page.setViewportSize({ width: 1440, height: 698 })
    await prepare(page, '560')
    await mode(page).press('Space')
    const session = await page.context().newCDPSession(page)
    const touch = (type: 'touchStart' | 'touchMove' | 'touchEnd', x = 0, y = 0) =>
      session.send('Input.dispatchTouchEvent', { type, touchPoints: type === 'touchEnd' ? [] : [{ x, y }] })
    const { x, y } = await box(handle(page))
    // When
    await touch('touchStart', x + 3, y + 200)
    await touch('touchMove', x - 77, y + 200)
    await size(page, 640)
    expect(await stored(page)).toBe('560')
    await touch('touchEnd')
    // Then
    await expect.poll(() => stored(page)).toBe('640')
    const body = page.locator('.ue1c-drawer-body')
    expect(await body.evaluate(el => el.scrollHeight - el.clientHeight)).toBeGreaterThan(0)
    await touch('touchStart', x + 200, y + 500)
    await touch('touchMove', x + 200, y + 300)
    await touch('touchEnd')
    await expect.poll(() => page.locator('.ue1c-drawer-body').evaluate(el => el.scrollTop)).toBeGreaterThan(0)
    await size(page, 640)
  })

  // allureid: 469264a7-fda2-4a29-9235-d3c373354f19
  test('отмена жеста восстанавливает ширину', async ({ page }) => {
    // Given
    await prepare(page, '580')
    await mode(page).press('Space')
    // When
    const { x, y } = await start(page)
    await page.mouse.move(x - 140, y)
    await size(page, 720)
    await handle(page).dispatchEvent('pointercancel', { pointerId: 1 })
    await page.mouse.move(x - 80, y)
    await page.mouse.up()
    // Then
    await size(page, 580)
    expect(await stored(page)).toBe('580')
    await expect(mode(page)).toBeChecked()
    await drag(page, -20)
    await size(page, 560)
    expect(await stored(page)).toBe('560')
  })

  // allureid: 8e0cd079-2ccc-441c-9807-c07974aa23de
  test('разделитель сообщает размеры и управляется клавиатурой', async ({ page }) => {
    // Given
    await prepare(page, '560')
    const max = await width(page) - 420
    const grip = handle(page)
    await page.keyboard.press('Shift+Tab')
    await expect(drawer(page).getByRole('link', {name: /на ЯМ в новой вкладке/})).toBeFocused()
    await page.keyboard.press('Shift+Tab')
    await expect(grip).toBeFocused()
    await expect(grip).toHaveAttribute('aria-orientation', 'vertical')
    await expect(grip).toHaveAttribute('aria-valuemin', '360')
    await expect(grip).toHaveAttribute('aria-valuemax', String(max))
    // When
    for (const [command, expected] of [['ArrowLeft', 576], ['ArrowRight', 560], ['Home', 360],
      ['ArrowRight', 360], ['End', max], ['ArrowLeft', max]] as const) {
      await page.keyboard.press(command)
      // Then
      await size(page, expected)
      await expect(grip).toHaveAttribute('aria-valuenow', String(expected))
      expect(await stored(page)).toBe(String(expected))
      await expect(grip).toBeFocused()
    }
  })

  // allureid: d72a805c-a127-4345-a208-20d17effab7a
  test('ограниченная область оставляет таблице 420 px', async ({ page }) => {
    // Given
    await prepare(page, '600')
    await area(page).evaluate(el => { el.style.width = '760px' })
    // When
    await size(page, 340)
    await drag(page, 100)
    await handle(page).press('End')
    // Then
    await size(page, 340)
    await expect(handle(page)).toHaveAttribute('aria-valuemin', '340')
    await expect(handle(page)).toHaveAttribute('aria-valuemax', '340')
    await controls(page)
  })

  // allureid: 64091176-dc83-4208-9696-ab2b0abf5e0f
  test('выбор общий для товаров и магазинов после перезагрузки', async ({ page }) => {
    // Given
    await prepare(page)
    // When
    await drag(page, 132)
    expect(await stored(page)).toBe('682')
    for (const [step, index] of [0, 2, 1, 1].entries()) {
      await page.keyboard.press('Escape')
      if (step === 3) await page.reload()
      await opener(page, index).click()
      // Then
      await expect(drawer(page).locator('h2')).toHaveText(products[index].name)
      await expect(drawer(page)).toContainText(products[index].store_slug)
      await size(page, 682)
    }
  })

  // allureid: 6adf69be-89dc-47cf-af37-250899d9a4d3
  test('временное сужение не заменяет предпочтение', async ({ page }) => {
    // Given
    await prepare(page, '800')
    await mode(page).press('Space')
    // When
    for (const w of [1440, 1051, 1050, 1440]) {
      await page.setViewportSize(viewport(w))
      // Then
      if (w === 1050) {
        await expect(handle(page)).toHaveCount(0)
        expect(await reserve(page)).toBe(0)
        expect((await box(drawer(page))).width).toBe(await width(page))
        const toolbar = await box(page.locator('.economics-toolbar'))
        expect((await box(drawer(page))).y).toBeGreaterThanOrEqual(toolbar.y + toolbar.height)
      } else {
        await size(page, Math.min(800, await width(page) - 420))
        await expect(handle(page)).toBeVisible()
      }
      expect(await stored(page)).toBe('800')
      await expect(mode(page)).toBeChecked()
    }
  })

  // allureid: 9c263378-80a1-4796-a23c-45a1b72c7271
  test('исходная ширина следует ширине окна', async ({ page }) => {
    // Given
    await prepare(page)
    // When
    for (const [w, expected] of [[1051, 520], [1350, 526.5], [1440, 550]]) {
      await page.setViewportSize(viewport(w))
      // Then
      await size(page, expected)
      expect(await stored(page)).toBeNull()
    }
  })

  for (const invalid of [
    // allureid: 23fb28e0-7c7a-4a3e-a72c-b66ff6ee144d
    '0',
    // allureid: 6a0fa0f6-a615-46f8-bdd9-f36e69a15cdd
    '-80',
    // allureid: 4c035bc2-065b-4ee9-8209-c19d30146620
    '620px',
    // allureid: efa16f10-16a4-4a7f-b286-5c7258103fbd
    'NaN',
    // allureid: 17d66b50-4ff8-41f5-9fc5-35420e43531a
    'Infinity',
  ]) {
    test('игнорирует неверную ширину ' + invalid, async ({ page }) => {
      // Given
      await prepare(page, invalid)
      await size(page, 550)
      // When
      await handle(page).press('ArrowLeft')
      await page.reload()
      await opener(page).click()
      // Then
      await size(page, 566)
      expect(await stored(page)).toBe('566')
    })
  }

  // allureid: c91e01cc-39f4-47a3-a939-94bd500fa97f
  test('при SecurityError чтения сохраняет управление', async ({ page }) => {
    // Given
    await page.addInitScript(k => {
      const get = Storage.prototype.getItem
      Storage.prototype.getItem = function (name) {
        if (name === k) throw new DOMException('', 'SecurityError')
        return get.call(this, name)
      }
    }, key)
    await prepare(page)
    // When
    await size(page, 550)
    await drag(page, 60)
    await size(page, 610)
    await handle(page).press('ArrowRight')
    // Then
    await size(page, 594)
    await page.keyboard.press('Escape')
    await expect(drawer(page)).toHaveCount(0)
  })

  // allureid: 5082c05c-7592-485e-b6af-77da6881d1ee
  test('ошибка записи не откатывает выбор', async ({ page }) => {
    // Given
    await page.addInitScript(k => {
      const set = Storage.prototype.setItem
      set.call(localStorage, k, '600')
      Storage.prototype.setItem = function (name, value) {
        if (name === k) throw new DOMException('', 'QuotaExceededError')
        set.call(this, name, value)
      }
    }, key)
    await prepare(page)
    await size(page, 600)
    // When
    await handle(page).press('ArrowLeft')
    await size(page, 616)
    await drag(page, 84)
    // Then
    await size(page, 700)
    expect(await stored(page)).toBe('600')
    await mode(page).press('Space')
    await expect(mode(page)).toBeChecked()
  })

  async function checkOverflow(page: Page) {
    const overflow = await drawer(page).locator('.ue1c-drawer-body, .ym-economics, .ym-economics *:not(option)').evaluateAll(
      nodes => nodes.filter(el => el.clientWidth && el.scrollWidth > el.clientWidth + 1)
        .map(el => [el.tagName, el.className, el.getAttribute('aria-label'), el.scrollWidth - el.clientWidth]))
    expect(overflow).toEqual([])
  }

  async function sweep(page: Page, points: number[], verify: (n: number) => Promise<void>) {
    const calc = calculator(page)
    const inner = () => calc.evaluate(el => el.clientWidth)
    const initial = await inner()
    const { x, y } = await start(page)
    for (const n of points) {
      await page.mouse.move(x + initial - n, y)
      await expect.poll(inner).toBe(n)
      await verify(n)
      await checkOverflow(page)
    }
    await page.mouse.up()
  }

  const orderKey = 'checkstock.yandex.unitEconomics.blockOrder.v1'
  const order = (page: Page) => drawer(page).locator('[data-block]').evaluateAll(nodes =>
    nodes.map(el => el.getAttribute('data-block')))
  const saveOrder = (page: Page, value: string) => page.evaluate(([k, v]) => localStorage.setItem(k, v), [orderKey, value])
  const readOrder = (page: Page) => page.evaluate(k => localStorage.getItem(k), orderKey)

  async function reloadOrder(page: Page, expected: string[]) {
    expect(await readOrder(page)).toBe(JSON.stringify(expected))
    await page.reload()
    await opener(page).click()
    await expect.poll(() => order(page)).toEqual(expected)
  }

  // allureid: 991ffe3c-dccf-482c-9487-dae8287d44d6
  test('перенос графика кнопкой и мышью сохраняет одинаковый порядок и фокус', async ({page}) => {
    // Given
    const calls = await prepare(page)
    const panel = drawer(page)
    const expected = ['chart', 'calculator', 'history']
    for (const method of ['button', 'drag']) {
      if (method === 'drag') {
        await saveOrder(page, '["calculator","chart","history"]')
        await page.reload()
        await opener(page).click()
        await expect(mode(page)).toBeVisible()
      }
      const initial = calls.length
      // When
      if (method === 'button') await panel.getByRole('button', {name: /^Выше · Динамика/}).press('Space')
      else await panel.getByTitle(/^Перетащить · Динамика/).dragTo(panel.getByRole('heading', {name: 'Расчёт чистой прибыли'}))
      // Then
      await expect.poll(() => order(page)).toEqual(expected)
      await expect(panel.locator('[data-block="chart"] h3 button')).toBeFocused()
      await expect(panel.getByRole('button', {name: /^Выше · Динамика/})).toBeDisabled()
      await expect(panel.getByRole('button', {name: 'Ниже · История по дням'})).toBeDisabled()
      for (const id of expected) {
        const section = panel.locator('[data-block="' + id + '"]')
        const title = section.locator('h3 button')
        await expect(title).toHaveAttribute('aria-expanded', String(id !== 'history'))
        await expect(section.locator('[id="' + await title.getAttribute('aria-controls') + '"]')).toHaveCount(1)
      }
      expect(calls).toHaveLength(initial)
      await reloadOrder(page, expected)
    }
  })

  // allureid: ec0895f4-4960-4ad1-951c-c1590f276905
  test('повреждённый JSON порядка заменяется после переноса истории', async ({page}) => {
    // Given
    await saveOrder(page, '[')
    await prepare(page)
    expect(await order(page)).toEqual(['calculator', 'chart', 'history'])
    // When
    await drawer(page).getByRole('button', {name: 'Выше · История по дням'}).click()
    // Then
    await reloadOrder(page, ['calculator', 'history', 'chart'])
  })

  // allureid: d553954a-2f6f-4b6d-baf6-ebbdbafa1c2b
  test('повтор графика в порядке не вытесняет историю', async ({page}) => {
    // Given
    await saveOrder(page, '["calculator","chart","chart"]')
    await prepare(page)
    const history = drawer(page).getByRole('button', {name: 'История по дням', exact: true})
    // When
    await history.click()
    // Then
    expect(await order(page)).toEqual(['calculator', 'chart', 'history'])
    await expect(history).toHaveAttribute('aria-expanded', 'true')
    await expect(drawer(page).locator('[data-block="history"] table')).toBeVisible()
  })

  // allureid: 7c717239-999d-48f5-84d8-74d32b960973
  test('временно скрытая история сохраняет своё место при переносе графика', async ({page}) => {
    // Given
    const initial = ['history', 'calculator', 'chart']
    await saveOrder(page, JSON.stringify(initial))
    await prepare(page)
    expect(await order(page)).toEqual(initial)
    await page.route(api + '/calculations**', route => {
      const params = new URL(route.request().url()).searchParams
      if (params.get('article') !== products[2].article) return route.fallback()
      return route.fulfill({json: {period_days: 7, period_mode: 'preset', period_from: '2026-09-27', period_to: '2026-10-03',
        calculations: [{article: products[2].article, store_slug: products[2].store_slug, ym_economics: {values, history: []}}]}})
    })
    // When
    await page.keyboard.press('Escape')
    await opener(page, 2).click()
    await expect.poll(() => order(page)).toEqual(['calculator', 'chart'])
    expect(await readOrder(page)).toBe(JSON.stringify(initial))
    await drawer(page).getByRole('button', {name: /^Выше · Динамика/}).click()
    // Then
    expect(await order(page)).toEqual(['chart', 'calculator'])
    await reloadOrder(page, ['history', 'chart', 'calculator'])
  })

  for (const cancellation of [
    // allureid: dc15381e-3b4a-43c9-98b0-d72e407e538d
    'потеря захвата',
    // allureid: 0d86d54b-aafc-4565-bc98-4d2ba52de3dd
    'сужение окна',
  ]) {
    test('отмена без записи ширины · ' + cancellation, async ({page}) => {
      // Given
      await prepare(page, '580')
      const writes: string[] = []
      await page.exposeFunction('recordWidth', (value: string) => writes.push(value))
      await page.evaluate(k => {
        const save = Storage.prototype.setItem
        Storage.prototype.setItem = function(name, value) {
          if (name === k) Reflect.get(window, 'recordWidth')(value)
          save.call(this, name, value)
        }
      }, key)
      const {x, y} = await start(page)
      await page.mouse.move(x - 120, y)
      await size(page, 700)
      // When
      await expect(handle(page)).toBeVisible()
      expect(await handle(page).evaluate(el => el.hasPointerCapture(1))).toBe(true)
      if (cancellation === 'потеря захвата') {
        await handle(page).evaluate(el => el.releasePointerCapture(1))
        await page.mouse.move(x - 121, y)
      } else {
        await page.setViewportSize(viewport(1050))
        await expect(handle(page)).toBeHidden()
      }
      // Then
      expect(await drawer(page).locator('.ue-drawer-resize').evaluate(el => el.hasPointerCapture(1))).toBe(false)
      await page.mouse.up()
      await page.setViewportSize(viewport(1440))
      await size(page, 580)
      expect(await stored(page)).toBe('580')
      expect(writes).toEqual([])
    })
  }

  // allureid: cce69990-b868-4988-8753-ad145ef5f07b
  test('перестановка блоков экономики сохраняет выбор и порядок', async ({ page }) => {
    // Given
    const calls = await prepare(page)
    const panel = drawer(page).getByRole('tabpanel')
    const titles = panel.getByRole('heading', { level: 3 })
    const chart = panel.getByRole('group', { name: /^Динамика/ })
    const daily = panel.getByRole('button', { name: 'История по дням', exact: true })
    const orders = panel.getByRole('checkbox', { name: 'Заказы' })
    await expect(titles).toHaveText(['Расчёт чистой прибыли', /^Динамика/, 'История по дням'])
    await mode(page).press('Space')
    const options = panel.getByRole('button', {name: 'Настройки графика', exact: true})
    await options.click()
    await orders.uncheck()
    await daily.press('Enter')
    // When
    await panel.getByRole('button', { name: 'Ниже · Расчёт чистой прибыли' }).press('Space')
    await expect(titles).toHaveText([/^Динамика/, 'Расчёт чистой прибыли', 'История по дням'])
    const calculation = panel.getByRole('button', { name: 'Расчёт чистой прибыли', exact: true })
    await calculation.click()
    await panel.getByTitle('Перетащить · История по дням').dragTo(titles.first())
    await calculation.click()
    // Then
    const saved = ['История по дням', /^Динамика/, 'Расчёт чистой прибыли']
    await expect(titles).toHaveText(saved)
    await expect(panel.getByRole('button', { name: 'Выше · История по дням' })).toBeDisabled()
    await expect(daily).toHaveAttribute('aria-expanded', 'true')
    await expect(mode(page)).toBeChecked()
    const toggle = panel.getByRole('button', { name: /^Динамика/ })
    await toggle.press('Space')
    await expect(chart).toBeHidden()
    await toggle.press('Enter')
    await expect(chart).toBeVisible()
    await expect(orders).not.toBeChecked()
    await options.click()
    await chart.locator('.ue1c-chart-hit').nth(2).hover()
    await expect(page.getByRole('tooltip')).toBeVisible()
    await page.keyboard.press('Escape')
    await expect(page.getByRole('tooltip')).toHaveCount(0)
    await expect(chart).toBeVisible()
    expect(calls).toHaveLength(1)
    await page.reload()
    await opener(page).click()
    await expect(titles).toHaveText(saved)
  })

  // allureid: 78ecf1d3-bb79-4a16-879e-c881b6534760
  test('подробный расчёт целиком на экране', async ({ page }) => {
    // Given
    await page.setViewportSize({ width: 1113, height: 1176 })
    const calls = await prepare(page, '590')
    const calc = calculator(page)
    // When
    await mode(page).press('Space')
    await drawer(page).getByRole('button', { name: 'История по дням', exact: true }).click()
    // Then
    const body = drawer(page).locator('.ue1c-drawer-body')
    await expect(body.locator('.ym-history tbody tr')).toHaveCount(7)
    expect(await body.evaluate(el => el.scrollHeight - el.clientHeight)).toBeLessThanOrEqual(1)
    const blocks = body.locator('.ym-block')
    await expect(blocks).toHaveCount(3)
    for (const block of await blocks.all()) await expect(block).toBeInViewport({ ratio: 1 })
    const head = calc.locator('header')
    await expect(head).toContainText('Модель работы · FBS')
    await expect(head.getByRole('switch')).toBeChecked()
    for (const name of ['Справка', 'Сбросить']) await expect(head.getByRole('button', { name })).toBeVisible()
    const summary = calc.locator('aside > div')
    await expect(summary).toHaveCount(4)
    expect((await box(calc.locator('aside'))).height).toBeLessThanOrEqual(26)
    const fonts = await body.locator('.ym-blocks :is(h3, h4, button, strong, label, input, select, td, th, text, small, caption)').evaluateAll(
      nodes => nodes.map(el => {
        const { fontSize, fontFamily } = getComputedStyle(el)
        return fontSize + ' ' + fontFamily
      }))
    expect([...new Set(fonts)]).toHaveLength(1)
    const weight = (el: Locator) => el.evaluate(node => getComputedStyle(node).fontWeight)
    const regular = await weight(calc.getByLabel('Цена без СПП'))
    expect(await weight(body.locator('.ym-history tbody th').first())).toBe(regular)
    expect(await weight(body.locator('.ym-history td').first())).toBe(regular)
    await expect(calc.getByRole('button', { name: 'Подобрать' })).toBeInViewport({ ratio: 1 })
    for (const name of ['Скидка СПП', 'Комиссия ЯМ', 'Логистика на один выкуп', 'Утилизация', 'Выбор категории']) {
      await expect(calc.getByLabel(name, { exact: true })).toBeInViewport({ ratio: 1 })
    }
    const ads = calc.getByRole('table', { name: 'Реклама за выбранный период' })
    await expect(ads.getByRole('columnheader')).toHaveText(['Канал', 'ДРР', 'На единицу', 'Всего', 'Пояснение'])
    await expect(ads.getByRole('rowheader')).toHaveText(['Буст продаж', 'Буст показов', 'Все каналы'])
    await expect(ads.getByText('По сумме заказов с учётом выкупа')).toBeInViewport({ ratio: 1 })
    await checkOverflow(page)

    // Окно ноутбука с панелью привычной ширины.
    await page.setViewportSize({ width: 1530, height: 750 })
    await size(page, 590)
    const [discounts, fees, logistics] = await Promise.all(['Скидки', 'Комиссии и платежи', 'Логистика']
      .map(name => box(calc.getByRole('heading', { name, exact: true }))))
    expect(discounts.x).toBeLessThan(fees.x)
    expect(fees.x).toBeLessThan(logistics.x)
    expect(discounts.y).toBe(fees.y)
    expect(fees.y).toBe(logistics.y)
    const [, chart, daily] = await Promise.all((await blocks.all()).map(box))
    expect(chart.width).toBeCloseTo((await box(calc)).width, 0)
    expect(chart.height).toBeGreaterThanOrEqual(220)
    expect(chart.y + chart.height).toBeLessThan(daily.y)
    const source = calc.getByText('Последняя цена продавца из API', { exact: true })
    await expect(source).toHaveCSS('opacity', '0')
    await calc.getByLabel('Цена без СПП').focus()
    await expect(source).toHaveCSS('opacity', '1')
    for (const block of await blocks.all()) {
      await block.evaluate(element => element.scrollIntoView({block: 'center'}))
      await expect(block).toBeInViewport({ ratio: 1 })
    }
    await checkOverflow(page)

    const layout = body.locator('.ym-blocks')
    const down = calc.getByRole('button', { name: 'Ниже · Расчёт чистой прибыли' })
    const up = calc.getByRole('button', { name: 'Выше · Расчёт чистой прибыли' })
    for (let step = 0; step < 2; step++) {
      await down.press('Space')
      expect((await box(calc)).width).toBeCloseTo((await box(layout)).width, 0)
    }
    const [chartAbove, historyAbove] = await Promise.all((await blocks.all()).slice(0, 2).map(box))
    expect(chartAbove.y + chartAbove.height).toBeLessThan(historyAbove.y)
    expect(chartAbove.width).toBeCloseTo((await box(layout)).width, 0)
    await up.press('Space')
    await up.press('Space')

    for (const viewport of [{ width: 1242, height: 698 }, { width: 1366, height: 768 }, { width: 1911, height: 935 }]) {
      await page.setViewportSize(viewport)
      await handle(page).press('End')
      const [first, second, third] = await Promise.all((await blocks.all()).map(box))
      expect(first.x + first.width).toBeLessThan(second.x)
      expect(Math.abs(first.y - second.y)).toBeLessThan(1)
      expect(third.x).toBe(second.x)
      expect(second.y + second.height).toBeLessThan(third.y)
      await expect(blocks.nth(1)).toBeInViewport({ ratio: 1 })
      await expect(blocks.nth(2)).toBeInViewport({ ratio: 1 })
      if (viewport.height >= 768) {
        await expect(calc).toBeInViewport({ ratio: 1 })
      } else {
        const action = calc.getByRole('button', { name: 'Подобрать' })
        await action.scrollIntoViewIfNeeded()
        await expect(action).toBeInViewport({ ratio: 1 })
      }
      await checkOverflow(page)
    }
    await drawer(page).getByRole('button', { name: 'Ниже · Расчёт чистой прибыли' }).press('Space')
    const reordered = await blocks.all()
    await expect(reordered[0]).toHaveAccessibleName(/^Динамика/)
    expect((await box(reordered[0])).x + (await box(reordered[0])).width).toBeLessThan((await box(calc)).x)
    await expect(mode(page)).toBeChecked()
    expect(calls).toHaveLength(1)
  })

  // allureid: 99814114-a4fc-445c-8ec0-6c51a65357d0
  test('компактная карточка и размеры графика при растягивании', async ({ page }) => {
    // Given
    await prepare(page)
    const panel = drawer(page).getByRole('tabpanel')
    const chart = panel.getByRole('group', { name: /^Динамика/ })
    const font = (element: Locator) => element.evaluate(el => getComputedStyle(el).fontSize)
    await panel.getByText('История по дням').click()
    const points = chart.locator('circle.is-margin')
    const initialMarker = await box(points.last())
    const initialHeight = (await box(chart)).height
    expect(initialHeight).toBeGreaterThanOrEqual(150)
    // When
    await sweep(page, [550, 640, 850, 340], async n => {
      // Then
      const rect = await box(chart)
      expect(rect.width).toBeGreaterThanOrEqual(n - 16)
      expect(rect.width).toBeLessThanOrEqual(n)
      expect(rect.height).toBeCloseTo(initialHeight, 0)
      await expect.poll(async () => (await box(points.last())).x - (await box(points.first())).x)
        .toBeGreaterThan(rect.width - 90)
      const marker = await box(points.last())
      expect(marker.width).toBeCloseTo(initialMarker.width, 1)
      expect(marker.height).toBeCloseTo(marker.width, 1)
      for (const tick of await chart.locator('text').all()) {
        const label = await box(tick)
        expect(label.x).toBeGreaterThanOrEqual(rect.x)
        expect(label.x + label.width).toBeLessThanOrEqual(rect.x + rect.width)
      }
      if (n === 550) {
        const price = await box(panel.getByLabel('Цена без СПП'))
        const cost = await box(panel.getByLabel('Закупочная стоимость'))
        expect(price.x + price.width).toBeLessThan(cost.x)
        expect(cost.y).toBeLessThan(price.y + price.height)
      }
      const heading = await font(panel.getByText('Расчёт чистой прибыли'))
      expect(await font(panel.getByText('История по дням'))).toBe(heading)
      const input = await font(panel.getByLabel('Цена без СПП'))
      expect(await font(panel.locator('label').filter({ hasText: /^Заказы$/ }))).toBe(input)
      expect(await font(panel.getByRole('cell').first())).toBe(input)
    })
  })

  // allureid: 3a574267-c377-469a-b3d9-2e470778e17c
  test('сетка переключается на 640 без перезагрузки', async ({ page }) => {
    // Given
    const calls = await prepare(page)
    const calc = calculator(page)
    for (const detailed of [true, false]) {
      await mode(page).press('Space')
      // When
      await sweep(page, [419, 420, 438, 479, 480, 550, 639, 640, 641, 639], async n => {
        // Then
        const summary = await box(calc.locator('aside'))
        const fields = await box(calc.locator('#yandex-calculator-inputs'))
        if (n < 640) expect(summary.y + summary.height).toBeLessThanOrEqual(fields.y)
        else expect(fields.x + fields.width).toBeLessThanOrEqual(summary.x)
        const prices = await box(calc.getByRole('heading', { name: 'Цены', exact: true }))
        const costs = await box(calc.getByRole('heading', { name: 'Расходы и выкуп' }))
        expect(prices.y === costs.y).toBe(n >= 420)
        if (n === 438) expect((await box(calc.locator('header'))).height).toBeLessThanOrEqual(30)
        if (detailed) {
          const first = await box(calc.getByText('Скидки', { exact: true }))
          const second = await box(calc.getByText('Логистика', { exact: true }))
          expect(first.y).toBeGreaterThanOrEqual(fields.y + fields.height)
          expect(first.y === second.y).toBe(n >= 420)
        }
      })
    }
    expect(calls).toHaveLength(1)
  })

  // allureid: 4e9c919b-147f-4f6d-b041-816974a73032
  test('перенос подписи ниже 420', async ({ page }) => {
    // Given
    await prepare(page, undefined, true)
    await mode(page).press('Space')
    const name = 'Перевод платежа (Эквайринг 1)'
    const calc = calculator(page)
    // When
    await sweep(page, [421, 420, 419, 345, 420], async n => {
      // Then
      const label = await box(calc.getByText(name, { exact: true }))
      const input = calc.getByLabel(name, { exact: true })
      await expect(input).toHaveValue('12,75')
      expect(label.y + label.height <= (await box(input)).y, 'Ширина расчёта ' + n).toBe(n < 420)
      const vat = await box(calc.getByText('НДС', { exact: true }))
      for (const name of ['НДС', 'НДС, сумма']) {
        const value = await box(calc.getByLabel(name, { exact: true }))
        expect(value.y).toBeLessThan(vat.y + vat.height)
        expect(value.x).toBeGreaterThanOrEqual(vat.x + vat.width)
      }
    })
    await drawer(page).getByText('История по дням').scrollIntoViewIfNeeded()
  })

  // allureid: cd617cf6-1d7f-435a-a0be-20563f0315b1
  test('загрузка завершается в новой ширине', async ({ page }) => {
    // Given
    let release!: () => void
    const calls = await prepare(page, undefined, false, new Promise<void>(resolve => { release = resolve }))
    await expect(drawer(page).getByLabel('Закрыть')).toBeFocused()
    await expect(drawer(page).getByRole('status')).toContainText('Загружаем данные товара…')
    await expect(calculator(page)).toHaveCount(0)
    // When
    await drag(page, 150)
    release()
    // Then
    await expect(drawer(page).getByText('История по дням')).toBeVisible()
    await expect(calculator(page)).toContainText('13,00')
    await size(page, 700)
    expect(calls).toHaveLength(1)
  })

  // allureid: 13faf81f-87bb-44e5-8fa7-b4ecb9ebd336
  test('фокус, параметры и история сохраняются при изменении размера', async ({ page }) => {
    // Given
    const calls = await prepare(page)
    const economics = drawer(page).getByRole('tab', { name: 'Экономика' })
    const params = drawer(page).getByRole('tab', { name: 'Параметры 1С' })
    await mode(page).press('Space')
    // When
    await page.setViewportSize(viewport(1200))
    await expect(mode(page)).toBeFocused()
    await drawer(page).getByText('История по дням').scrollIntoViewIfNeeded()
    await economics.press('ArrowRight')
    await expect(params).toBeFocused()
    await handle(page).press('ArrowLeft')
    // Then
    await expect(handle(page)).toBeFocused()
    await expect(params).toHaveAttribute('aria-selected', 'true')
    await expect(drawer(page).getByRole('tabpanel')).toContainText('500')
    await params.press('ArrowLeft')
    await expect(economics).toBeFocused()
    await economics.press('End')
    await expect(params).toBeFocused()
    await params.press('Home')
    await expect(economics).toBeFocused()
    await expect(mode(page)).toBeChecked()
    await page.keyboard.press('Escape')
    await expect(opener(page)).toBeFocused()
    expect(calls).toHaveLength(1)
  })

  // allureid: ef59f992-0684-4258-9f82-ab605f8ec495
  test('выбор ширины не влияет на Ozon', async ({ page, browser, baseURL }) => {
    // Given
    await assignToggle(browser, baseURL!, flag, [2])
    const old = {
      'checkstock.ozon.unitEconomics.drawerWidth.v1': '780',
      'checkstock.ozon.unitEconomics.blockOrder.v1': '["history","chart","calculator","promotions"]',
      'checkstock.unit-economics-ozon.columns.2': '{"scale":100,"calculatorScale":150}',
    }
    await page.evaluate(values => {
      for (const [k, v] of Object.entries(values)) localStorage.setItem(k, v)
    }, old)
    const toggle = page.getByRole('button', {name: 'Колонки', exact: true})
    const percent = page.getByLabel('Масштаб калькулятора в процентах')
    async function ozon() {
      const {calculator: calc, mode} = await openOzonCalculator(page)
      await mode.press('Space')
      await expect(calc.getByText('Кошелёк, %')).toBeVisible()
      await expect(calc.getByRole('combobox', {name: 'Категория Ozon'})).toBeVisible()
      await expect(handle(page)).toHaveCount(0)
      await expect(drawer(page).locator('[data-block]')).toHaveCount(0)
      await expect(calc).not.toContainText(/режим просмотра/i)
      await expect(drawer(page).getByRole('tabpanel')).toHaveCSS('zoom', '1')
      await toggle.click()
      await expect(page.getByLabel('Масштаб таблицы в процентах')).toBeVisible()
      await expect(percent).toHaveCount(0)
      await toggle.click()
      expect(await page.evaluate(keys => keys.map(k => localStorage.getItem(k)), Object.keys(old))).toEqual(Object.values(old))
      return [(await box(drawer(page))).width, (await box(page.locator('.ue1c-table-card'))).width,
        await calc.locator('input,button').evaluateAll(nodes => nodes.map(el => el.matches(':disabled')))]
    }
    const before = await ozon()
    expect(await stored(page)).toBeNull()
    // When
    await prepare(page)
    await drag(page, 250)
    await toggle.click()
    await percent.fill('120')
    await percent.press('Enter')
    await toggle.click()
    await drawer(page).getByRole('button', {name: /^Выше · Динамика/}).click()
    // Then
    expect(await ozon()).toEqual(before)
    await prepare(page)
    await size(page, 800)
    await expect(drawer(page).getByRole('heading', {level: 3}).first()).toHaveText(/^Динамика/)
    await toggle.click()
    await expect(percent).toHaveValue('120')
  })

  for (const w of [
    // allureid: 8919700a-9409-43d3-b3fa-1456a939b287
    320,
    // allureid: 6588855f-71bb-42c1-920d-3d39a4fe8234
    390,
  ]) {
    test('длинные значения и сообщения при ' + w, async ({ page }) => {
      // Given
      await page.setViewportSize({ width: w, height: 740 })
      await prepare(page, undefined, true)
      const calc = calculator(page)
      // When
      for (const detailed of [false, true]) {
        if (detailed) await mode(page).press('Space')
        // Then
        await expect(handle(page)).toHaveCount(0)
        expect((await box(drawer(page))).width).toBe(await width(page))
        const summary = await box(calc.locator('aside'))
        expect(summary.y + summary.height).toBeLessThanOrEqual((await box(calc.locator('#yandex-calculator-inputs'))).y)
        await expect(calc.locator('aside').getByText('ROI').locator('..')).toContainText('—')
        await expect(drawer(page).locator('h2')).toHaveText('Я'.repeat(120))
        await expect(calc.getByLabel('Цена без СПП')).toHaveValue(/12\s345\s678,9/)
        await expect(calc.getByLabel('Затраты на ФФ')).toHaveValue('0')
        await expect(calc).toContainText(/-123\s456,78\s₽/)
        for (const message of messages) await expect(calc.getByText(message)).toBeVisible()
        await checkOverflow(page)
        await drawer(page).getByText('История по дням').scrollIntoViewIfNeeded()
        await expect(drawer(page).getByLabel('Закрыть')).toBeInViewport()
      }
      await drawer(page).getByRole('tab', { name: 'Параметры 1С' }).click()
      await expect(drawer(page).getByText('Параметры расчёта')).toBeVisible()
      await drawer(page).getByLabel('Закрыть').click()
      await expect(opener(page)).toBeVisible()
    })
  }
})
