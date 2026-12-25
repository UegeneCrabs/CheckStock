import { expect, test } from '@playwright/test'
import type { Locator, Page, Route } from '@playwright/test'
import { assignToggle, flag, legacy, startSession, yandexFlag } from './redirect-fixtures'

const wbPath = '/sales/unit-economics-1c'
const ozonPath = wbPath + '/ozon'
const yandexPath = wbPath + '/yandex-market'
const ozonApi = '/api/unit-economics-1c/ozon'
const yandexApi = legacy + '/static/checkstock-ui/api/v2' + yandexPath
const yandexMarketApi = legacy + '/static/checkstock-ui/api/v2/marketplaces/yandex-market'
const versions = [
  { name: 'WB FastAPI', path: wbPath, react: false, marketplace: 'WB' },
  { name: 'Ozon FastAPI', path: ozonPath, react: false, marketplace: 'OZON' },
  { name: 'Яндекс Маркет FastAPI', path: yandexPath, react: false, marketplace: 'YANDEX MARKET' },
  { name: 'Ozon React', path: ozonPath, react: true, marketplace: 'OZON' },
  { name: 'Яндекс Маркет React', path: yandexPath, react: true, marketplace: 'YANDEX MARKET' },
] as const
type Version = typeof versions[number]
type StockStatus = string | null | undefined
type MarkerSample = { drr: number | null; quantities: [number | null, number | null, number | null] }
const longCode = 'WWWWWWWWWWWWWWWW-2027'
const longComment = 'Проверить остатки перед следующей поставкой в центральный склад'

const markerSamples: MarkerSample[] = [
  { drr: null, quantities: [6, 42, null] },
  { drr: 11, quantities: [0, null, 4] },
  { drr: 12, quantities: [null, 0, 0] },
  { drr: 18, quantities: [2, 3, 4] },
]

const green = ['rgb(231, 244, 236)', 'rgb(40, 91, 65)']
const red = ['rgb(251, 234, 234)', 'rgb(136, 61, 61)']
const yellow = ['rgb(252, 243, 209)', 'rgb(113, 87, 19)']
const palette = [green, red, yellow]
const colorSamples = [
  ...['GOOD', 'NORMAL', '  gOoD  ', '  nOrMaL  '].map(status => ({ status, colors: green })),
  ...['SHORT', 'SHORT1', 'SHORT5', '  sHoRt12  ', 'LOW', '  lOw  ', 'Мало', '  мАлО  ']
    .map(status => ({ status, colors: red })),
  ...['OVER', '  oVeR  '].map(status => ({ status, colors: yellow })),
]
const neutral = ['PENDING', 'SHORT-1', 'SHORT1A', 'SHORT 1', 'NOTSHORT1', 'GOODNESS', 'LOWER', 'OVERDUE', 'Мало места']
const rows = (page: Page) => page.locator('.ue1c-redesign-table tbody tr')
const badge = (row: Locator) => row.locator('.ue1c-tag-status')
const productRow = (page: Page, index: number) => rows(page).filter({
  has: page.getByRole('button', { name: `SKU-${String(index + 1).padStart(2, '0')}`, exact: true }),
})

function products(statuses: StockStatus[], marketplace: string, samples?: MarkerSample[], typography = false) {
  return statuses.map((status, i) => {
    const article = `SKU-${String(i + 1).padStart(2, '0')}`
    const store = i % 2 === 0 ? 'rimili' : 'test-ozon'
    const sample = samples?.[i % samples.length]
    const [fbs, fbo, fulfillment] = sample?.quantities ?? [2, 9, 4]
    const drr = sample?.drr
    return {
      id: store + ':' + article, article, name: article, marketplace, store_slug: store, store_name: store,
      ...(typography && i === 1 && { barcode: '2000000000002' }),
      is_new: i % 2 === 0, sales_days: 4, period_issues: [], data_issues: [],
      price: {}, details: {}, product_settings: {}, glued_products: [], history: [],
      tag_data: { status, code: typography && i === 23 ? longCode : 'X7', ends: 'W21 2027' },
      stock: { total: 15, fbs, fbo, fulfillment, sellable: 11, days: 7,
        fulfillment_locations: fulfillment == null ? [] : [{ name: 'ФФ', quantity: fulfillment }],
        ...(sample && { inbound: 5, inbound_partial: true, inbound_message: 'Часть поставок уточняется.' }) },
      current_economics: typography ? { roi: i === 0 ? -12 : i } : {},
      economics_7d: { turnover: 100 - i, ...(typography && { margin: i === 0 ? -123456789012.75 : i }) },
      advertising: sample ? { drr, drr_spend: drr, orders_amount: 100, buyout_percent: 100,
        drr_basis: { spend: drr, turnover: 100, buyout_percent: 100, drr },
        sales_spend: drr, sales_revenue: 100, sales_drr: drr } : { drr: 11 },
    }
  })
}

async function open(page: Page, ui: string, version: Version, statuses: StockStatus[], hold?: Promise<void>, samples?: MarkerSample[], typography = false) {
  const data = products(statuses, version.marketplace, samples, typography)
  const origin = version.react ? ui : legacy
  const calls: string[] = []
  const result = async (route: Route) => {
    const url = new URL(route.request().url())
    const article = url.searchParams.get('article')
    if (article) {
      await route.fulfill({ json: { ok: true, product: data.find(row => row.article === article) } })
      return
    }
    calls.push(`${route.request().method()} ${url.pathname}${url.search}`)
    await hold
    await route.fulfill({ json: { ok: true, products: data, calculations: data, period_days: 7,
      period_from: '2026-10-01', period_to: '2026-10-07', period_mode: 'preset' } })
  }
  if (version.react) {
    await page.route(legacy + '/static/checkstock-ui/api/ui/context', route => route.fulfill({ json: {
      economics_preview: true, stores: ['rimili', 'test-ozon'].map(slug => ({ slug, name: slug, marketplaces: [version.marketplace] })),
    } }))
    if (version.path === ozonPath) {
      const api = legacy + '/static/checkstock-ui' + ozonApi
      await page.route(api + '/catalog**', route => route.fulfill({ json: { products: data } }))
      await page.route(api + '/metrics**', result)
    } else {
      await page.route(yandexMarketApi + '/products', route => route.fulfill({ json: { products: data } }))
      await page.route(yandexMarketApi + '/turnover**', route => route.fulfill({ json: {
        ok: true, turnovers: data.map(row => ({ store_slug: row.store_slug, product_key: row.article, turnover: row.economics_7d.turnover })),
        period_days: 7, period_mode: 'preset', period_from: '2026-10-01', period_to: '2026-10-07',
      } }))
      await page.route(yandexApi + '/stock', route => route.fulfill({ json: { stock: data.map(row => ({ ...row, ...row.stock })) } }))
      await page.route(yandexApi + '/calculations**', result)
    }
  } else {
    await page.route(url => url.origin === origin && (version.path === ozonPath
      ? url.pathname === ozonApi
      : url.pathname === version.path && url.searchParams.get('data') === '1' && !url.searchParams.has('commissions')), result)
    if (typography) await page.route(url => url.origin === origin && url.searchParams.get('commissions') === '1',
      route => route.fulfill({ json: { ok: true, items: [] } }))
  }
  if (version.path === ozonPath) {
    const api = legacy + (version.react ? '/static/checkstock-ui' : '') + ozonApi
    await page.route(api + '/table-version**', route => route.fulfill({ json: {} }))
    await page.route(api + '/table-events**', route => route.fulfill({ status: 204 }))
  }
  const comments = typography ? [0, 23].map(i => ({
    article: data[i].article, store_slug: data[i].store_slug, text: i ? longComment : 'Проверить поставку',
  })) : []
  await page.route('**/api/unit-economics-1c/product-comments/**', route => route.fulfill({ json: { ok: true, comments } }))
  await page.goto(origin + version.path + '?period_days=7' + (version.react ? '' : '&ui=legacy'),
    { waitUntil: 'domcontentloaded' })
  return calls
}

async function eachVersion(page: Page, run: (version: Version) => Promise<void>) {
  for (const version of versions) await test.step(version.name, async () => {
    await page.unrouteAll({ behavior: 'wait' })
    await run(version)
  })
}

function readColors(element: Element) {
  const style = getComputedStyle(element)
  return [style.backgroundColor, style.color]
}

async function expectColors(sample: Locator, colors: string[], label?: string) {
  await expect.configure({ soft: true }).poll(() => sample.evaluate(readColors), { message: label, timeout: 1250 }).toEqual(colors)
}

const statusHeader = (page: Page) => page.locator('.ue1c-subhead-row th').filter({ hasText: 'Статус стока' })
const totals = (page: Page) => page.locator('.ue1c-totals-row')
const nameCell = (row: Locator) => row.locator('.ue1c-product-name')
function luminance(color: string) {
  const channels = color.match(/\d+/g)!.map(Number).map(value => value / 255)
  return channels.reduce((sum, channel, i) => sum + [0.2126, 0.7152, 0.0722][i] *
    (channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4), 0)
}

test.describe.configure({ timeout: 120_000 })
test.use({ actionTimeout: 10_000, navigationTimeout: 15_000 })
test.beforeEach(async ({ page, browser, baseURL }) => {
  await assignToggle(browser, baseURL!, flag, [2])
  await assignToggle(browser, baseURL!, yandexFlag, [2])
  await startSession(page, legacy, 'a')
  await startSession(page, baseURL!, 'a')
})

// allureid: 910e092a-207b-410d-b903-5a54370ab59e
test('палитра статуса берётся из полного значения тега', async ({ page, baseURL }) => {
  await eachVersion(page, async version => {
    // Given
    const statuses = colorSamples.map(sample => sample.status)
    // When
    await open(page, baseURL!, version, statuses)
    await expect(totals(page)).toContainText('Итого · ' + statuses.length)
    await statusHeader(page).scrollIntoViewIfNeeded()
    // Then
    for (const [i, sample] of colorSamples.entries()) {
      const row = productRow(page, i)
      await expect(badge(row)).toHaveText(sample.status.trim())
      await expectColors(badge(row), sample.colors, `${version.name}: ${sample.status}`)
      if (['GOOD', 'SHORT1', 'SHORT5', 'OVER'].includes(sample.status)) {
        for (const value of ['2', '9', '4', '7'])
          await expect.soft(row.getByText(value, { exact: true }).first()).toBeVisible({ timeout: 1000 })
      }
    }
  })
})

// allureid: e33b1082-d1f0-4b5e-918c-876cec04dc4f
test('неизвестные статусы и прочерки остаются нейтральными', async ({ page, baseURL }) => {
  await eachVersion(page, async version => {
    // Given
    const statuses = [...neutral, '', null, undefined, 'SHORT1', 'OVER']
    // When
    await open(page, baseURL!, version, statuses)
    await expect(totals(page)).toContainText('Итого · ' + statuses.length)
    // Then
    const baseline = version.react ? ['rgb(226, 232, 240)', 'rgb(67, 81, 106)'] : ['rgb(241, 243, 247)', 'rgb(82, 96, 120)']
    for (const [i, status] of neutral.entries()) {
      const sample = badge(productRow(page, i))
      await expect(sample).toHaveText(status)
      await expectColors(sample, baseline, `${version.name}: ${status}`)
    }
    const index = await badge(productRow(page, 0)).evaluate(el => (el.closest('td') as HTMLTableCellElement).cellIndex)
    for (const i of [9, 10, 11]) {
      const cell = productRow(page, i).locator('td').nth(index)
      await expect.soft(cell).toHaveText('—', { timeout: 1000 })
      for (const colors of await badge(cell).evaluateAll(elements => elements.map(el => {
        const style = getComputedStyle(el)
        return [style.backgroundColor, style.color]
      }))) expect.soft(palette).not.toContainEqual(colors)
    }
    await expect(totals(page).locator('th').nth(index)).toHaveText('—')
    await expectColors(badge(productRow(page, 12)), red)
    await expectColors(badge(productRow(page, 13)), yellow)
  })
})

// allureid: abbec870-6b0a-4ad6-808f-c6deca36ebe8
test('цвет ограничен плашкой и текст читается при 1125 и 390 px', async ({ page, baseURL }) => {
  await eachVersion(page, async version => {
    // Given
    const statuses = ['GOOD', 'GOOD', 'SHORT5', 'SHORT5', 'OVER', 'OVER']
    await open(page, baseURL!, version, statuses)
    await expect(badge(rows(page))).toHaveCount(statuses.length)
    // У шаблонных строк один фон. Добавляем второй фон только для замера контраста.
    if (!version.react) await page.addStyleTag({ content: `
      .ue1c-redesign-table tbody tr:nth-child(even) td { background-color: #f3f4f6; }
    ` })
    for (const width of [1125, 390]) {
      // When
      await page.setViewportSize({ width, height: 844 })
      await page.evaluate(() => document.fonts.ready)
      const backgrounds: string[] = []
      for (const [i, status] of statuses.entries()) {
        const row = productRow(page, i)
        const sample = badge(row)
        await expect(async () => {
          await sample.evaluate(el => el.scrollIntoView({ block: 'center', inline: 'end' }))
          await expect(sample).toBeInViewport({ timeout: 500 })
        }).toPass({ timeout: 5000 })
        // Then
        await expect(sample).toHaveText(status)
        await expectColors(sample, palette[Math.floor(i / 2)], `${version.name} ${width}px: ${status}`)
        const styling = await sample.evaluate(el => {
          const cell = el.closest('td')!
          const style = getComputedStyle(el)
          const range = document.createRange()
          range.selectNodeContents(el)
          const text = range.getBoundingClientRect()
          const box = el.getBoundingClientRect()
          function geometry() {
            const rect = el.getBoundingClientRect()
            return [rect.x, rect.y, rect.width, rect.height, style.borderRadius, style.padding]
          }
          const colored = {
            background: style.backgroundColor, color: style.color,
            cellBackground: getComputedStyle(cell).backgroundColor,
            neighborBackground: getComputedStyle(cell.nextElementSibling!).backgroundColor,
            contained: text.left >= box.left - 1 && text.right <= box.right + 1 && text.bottom <= box.bottom + 1,
            border: style.borderTopWidth,
            pseudo: getComputedStyle(el, '::before').content,
          }
          const original = geometry()
          const classes = el.getAttribute('class')!
          el.classList.remove('is-normal', 'is-low', 'is-over')
          const neutral = geometry()
          el.setAttribute('class', classes)
          return { ...colored, original, neutral }
        })
        backgrounds.push(styling.cellBackground)
        expect.soft(styling).toMatchObject({ cellBackground: styling.neighborBackground, contained: true, border: '0px', pseudo: 'none' })
        expect.soft(styling.original).toEqual(styling.neutral)
        expect.soft((luminance(styling.background) + 0.05) / (luminance(styling.color) + 0.05)).toBeGreaterThanOrEqual(4.5)
        await expect(row.locator('.ue1c-code-pill')).toHaveText('X7')
        await expect(row.locator('.ue1c-code-pill')).toHaveCSS('color', 'rgb(36, 78, 217)')
        await expect(row.locator('.ue1c-new-badge')).toHaveText(i % 2 === 0 ? 'Новинка' : 'Обычный')
        await expect(row.getByText('W21 2027', { exact: true })).toBeVisible()
      }
      for (let i = 0; i < backgrounds.length; i += 2) expect.soft(backgrounds[i]).not.toBe(backgrounds[i + 1])
    }
  })
})

// allureid: ae88666c-fc9d-486f-bf11-efa2bcda931b
test('цвет следует за товаром при пагинации, сортировке, отборе и переносе группы', async ({ page, baseURL }) => {
  await eachVersion(page, async version => {
    // Given
    const statuses = Array.from({ length: 24 }, (_, i) => ['GOOD', 'SHORT1', 'OVER', 'SHORT5'][Math.floor(i / 2) % 4])
    let release!: () => void
    const hold = new Promise<void>(resolve => { release = resolve })
    let calls: string[]
    try {
      calls = await open(page, baseURL!, version, statuses, hold)
      await expect(page.locator('.ue1c-load-state:visible, .economics-skeleton:visible').first()).toBeVisible()
    } finally { release() }
    await expect(totals(page)).toContainText('Итого · 24')
    const data = products(statuses, version.marketplace)
    const statusOf = new Map(data.map(row => [row.article, row.tag_data.status]))
    const colorsOf = new Map(colorSamples.map(sample => [sample.status, sample.colors]))
    const snapshot = async () => {
      const articles = await nameCell(rows(page)).allTextContents()
      for (const [i, article] of articles.entries()) {
        const status = statusOf.get(article.trim())!
        await expect(badge(rows(page).nth(i))).toHaveText(status)
        await expectColors(badge(rows(page).nth(i)), colorsOf.get(status)!, `${version.name}: ${article}`)
      }
      return articles.map(article => article.trim())
    }
    // When
    const first = await snapshot()
    await page.getByRole('button', { name: 'Следующая страница' }).click()
    const second = await snapshot()
    expect(second).toHaveLength(4)
    expect([...first, ...second].sort()).toEqual(data.map(row => row.article))
    expect(statusOf.get(first[0])).not.toEqual(statusOf.get(second[0]))
    await page.getByRole('button', { name: 'Предыдущая страница' }).click()
    expect(await snapshot()).toEqual(first)

    for (const direction of version.react ? ['desc', 'asc'] : ['asc', 'desc']) {
      if (version.react) await statusHeader(page).getByRole('button', { name: 'Сортировка · Статус стока' }).click()
      else {
        const filter = statusHeader(page).getByRole('button', { name: 'Фильтр по столбцу' })
        await filter.evaluate(async el => {
          el.scrollIntoView({ inline: 'center', block: 'nearest' })
          await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))
        })
        await filter.click()
        await page.locator(`.tf-popover:visible .tf-sort-btn[data-dir="${direction}"]`).click()
      }
      const visible = (await snapshot()).map(article => statusOf.get(article)!)
      expect(visible).toEqual(visible.slice().sort((a, b) => a.localeCompare(b, 'ru') * (direction === 'asc' ? 1 : -1)))
    }
    const store = page.getByRole('combobox', { name: 'Магазин' })
    await store.selectOption('rimili')
    expect((await snapshot()).sort()).toEqual(data.filter(row => row.store_slug === 'rimili').map(row => row.article))
    await store.selectOption(version.react && version.path === yandexPath ? '' : 'all')

    const statusIndex = () => badge(rows(page)).first().evaluate(el => (el.closest('td') as HTMLTableCellElement).cellIndex)
    const before = await statusIndex()
    const columns = page.getByRole('button', { name: 'Колонки' })
    await columns.click()
    await page.locator('.ue1c-column-option').filter({ has: page.getByRole('checkbox', { name: 'Тег', exact: true }) })
      .getByRole('button', { name: 'Выше', exact: true }).click()
    await columns.click()
    // Then
    const after = await statusIndex()
    expect(after).toBeLessThan(before)
    await snapshot()
    expect(calls).toHaveLength(1)
    expect(calls[0]).toMatch(/^GET .*period_days=7/)
    await page.reload()
    await expect(totals(page)).toContainText('Итого · 24')
    expect(await statusIndex()).toBe(after)
    await snapshot()
    expect(calls).toEqual([calls[0], calls[0]])
  })
})

const metricValues = (scope: Locator) => scope.locator('.ue1c-drr, .ue1c-stock-channel')

const table = (page: Page) => page.locator('.ue1c-redesign-table')
const columnsButton = (page: Page) => page.getByRole('button', { name: 'Колонки' })
const columnOption = (page: Page, name: string) => page.getByRole('checkbox', { name, exact: true })
const hasCommentEditing = (version: Version) => !version.react || version.path !== yandexPath

async function openTypography(page: Page, origin: string, version: Version) {
  const statuses = Array.from({ length: 24 }, (_, i) => ['gOoD', 'SHORT5', 'OVER', null][i % 4])
  await open(page, origin, version, statuses, undefined, markerSamples, true)
  await expect(totals(page)).toContainText('Итого · 24')
  if (!await page.locator('.ue1c-comment-input').count()) {
    await columnsButton(page).click()
    await columnOption(page, 'Комментарии').check()
    await columnsButton(page).click()
  }
  await expect(productRow(page, 0).locator('textarea')).toHaveValue(hasCommentEditing(version) ? 'Проверить поставку' : '')
  await page.evaluate(() => document.fonts.ready)
}

async function expectTypography(cells: Locator, size: number, weight: string, lineHeight?: number) {
  const mismatches = await cells.evaluateAll((elements, expected) => {
    const family = getComputedStyle(document.body).fontFamily
    return elements.flatMap(cell => {
      const targets = [cell, ...cell.querySelectorAll('strong, span, small, sup, abbr, textarea, .tf-th-label, .economics-column-help')]
      return targets.flatMap(element => {
        if (element.closest('[popover], [role="tooltip"], dialog') ||
          (!element.textContent?.trim() && !element.matches('textarea'))) return []
        const style = getComputedStyle(element)
        if (style.fontFamily === family && Math.abs(parseFloat(style.fontSize) - expected.size) < .02 &&
          style.fontWeight === expected.weight &&
          (expected.lineHeight === undefined || Math.abs(parseFloat(style.lineHeight) - expected.lineHeight) < .02)) return []
        return [`${element.className || element.tagName} "${element.textContent?.trim().slice(0, 40)}": ${style.fontSize}/${style.lineHeight} ${style.fontWeight} ${style.fontFamily}`]
      })
    }).filter((value, i, values) => values.indexOf(value) === i).slice(0, 16)
  }, { size, weight, lineHeight })
  expect.soft(mismatches).toEqual([])
}

const dataCells = (page: Page) => table(page).locator('tbody td:not(:first-child)')
const tableWidths = [[390, 11], [1110, 11], [1920, 12.32]] as const

async function expectHeadTypography(page: Page, size: number) {
  const head = table(page).locator('thead')
  await expectTypography(head.locator('.ue1c-header-group'), size, '700', size * 1.15)
  await expectTypography(head.locator('.ue1c-subhead-row th, .ue1c-group-row th[rowspan]:not([data-column-group="product"])'),
    size, '700', size * 1.06)
  await expectTypography(head.locator('.ue1c-totals-row th:not([data-column-group="product"])'),
    size, '700', size * 1.1)
}

// allureid: 5afb523a-474d-48f2-a996-ff00b06c4aef
test('Д1 · типографика товарных строк', async ({ page, baseURL }) => {
  await eachVersion(page, async version => {
    // Given
    await openTypography(page, baseURL!, version)
    const longAmount = productRow(page, 0).getByText(/-123\s456\s789\s012,75/)
    // When
    for (const [width, size] of tableWidths) {
      await page.setViewportSize({ width, height: 900 })
      // Then
      await expect(longAmount).toHaveCount(1)
      await expectTypography(dataCells(page), size, '700', size * 1.45)
    }
    const draft = productRow(page, 1).locator('textarea')
    if (hasCommentEditing(version)) await draft.fill('Черновик')
    else await expect(draft).toBeDisabled()
    await expect(draft).toHaveCSS('font-family', await page.locator('body').evaluate(el => getComputedStyle(el).fontFamily))
    await expect(draft).toHaveCSS('font-size', '12.32px')
  })
})

// allureid: 885818fd-214a-49d3-930e-4d3b552963d7
test('Д2 · шапка, итоги и независимые масштабы', async ({ page, baseURL }) => {
  await eachVersion(page, async version => {
    // Given
    await page.setViewportSize({ width: 1110, height: 900 })
    await openTypography(page, baseURL!, version)
    await expectHeadTypography(page, 12)
    if (!version.react) return

    await columnsButton(page).click()
    const header = page.getByLabel('Масштаб шапки в процентах')
    const body = page.getByLabel('Масштаб таблицы в процентах')
    async function setScale(input: Locator, value: string) {
      await input.fill(value)
      await input.press('Enter')
    }
    // When
    await setScale(header, '120')
    // Then
    await expectHeadTypography(page, 14.4)
    await expectTypography(dataCells(page), 11, '700', 11 * 1.45)
    await setScale(header, '100')
    await setScale(body, '150')
    await expectHeadTypography(page, 12)
    await expectTypography(dataCells(page), 16.5, '700', 16.5 * 1.45)
    await setScale(header, '120')
    await page.reload()
    await expect(totals(page)).toContainText('Итого · 24')
    await expect(productRow(page, 0).locator('textarea')).toHaveValue(hasCommentEditing(version) ? 'Проверить поставку' : '')
    await columnsButton(page).click()
    await expect(header).toHaveValue('120')
    await expect(body).toHaveValue('150')
    await expectHeadTypography(page, 14.4)
    await expectTypography(dataCells(page), 16.5, '700', 16.5 * 1.45)
  })
})

// allureid: 2ff26bc2-a15f-4153-b2cf-1ef14100db6e
test('Д3 · смысловое оформление и колонка «Товар»', async ({ page, baseURL, context }) => {
  await eachVersion(page, async version => {
    // Given
    await openTypography(page, baseURL!, version)
    const first = productRow(page, 0)
    const product = first.locator('td').first()
    // When
    for (const width of [1110, 390]) {
      await page.setViewportSize({ width, height: 900 })
      // Then
      for (const [i, label] of ['gOoD', 'SHORT5', 'OVER'].entries()) {
        const sample = badge(productRow(page, i))
        await expect(sample).toHaveText(label)
        await expectColors(sample, palette[i])
      }
      await expect(first.locator('.ue1c-code-pill')).toHaveCSS('color', 'rgb(36, 78, 217)')
      await expect(first.locator('.ue1c-new-badge')).toHaveText('Новинка')
      await expect(first.locator('td.ue1c-roi-negative')).toContainText('-12')
      const inbound = first.locator('td').filter({ hasText: /^≥ 5(?: \*)?$/ })
      await expect.soft(inbound).toBeVisible({ timeout: 1000 })
      if (await inbound.count()) {
        expect.soft(await inbound.evaluate(cell => cell.getAttribute('title') || cell.querySelector('[title]')?.getAttribute('title')))
          .toMatch(/поставок|поставк[аи]/i)
      }
      await expect(nameCell(first)).toHaveText('SKU-01')
      await expect(product.getByRole('button', { name: 'SKU-01', exact: true })).toBeVisible()
      const productHead = table(page).locator('thead th[data-column-group="product"]')
      await expect(productHead.first()).toHaveCSS('font-size', version.react ? '12px' : version.path === ozonPath ? '9.5px' : '10px')
      await expect(productHead.last()).toHaveCSS('font-size', version.react ? '12px' : '11px')
      await expect(nameCell(first)).toHaveCSS('font-size', version.react || version.path === ozonPath ? '12px' : '11px')
    }
    if (!version.react) {
      await context.grantPermissions(['clipboard-read', 'clipboard-write'], { origin: legacy })
      const second = productRow(page, 1)
      const drawer = page.locator('.ue1c-drawer')
      const title = drawer.locator('.ue1c-drawer-head h2')
      const initialDrawer = await drawer.getAttribute('aria-hidden')
      const initialTitle = await title.textContent()
      for (const [label, value] of [['артикул', 'SKU-02'], ['баркод', '2000000000002']]) {
        await second.getByRole('button', { name: `Скопировать ${label} ${value}` }).click()
        await expect.poll(() => page.evaluate(() => navigator.clipboard.readText())).toBe(value)
        await expect(drawer).toHaveAttribute('aria-hidden', initialDrawer!)
        await expect(title).toHaveText(initialTitle!)
      }
      await nameCell(second).click()
      await expect(drawer).toHaveClass(/is-open/)
      await expect(title).toHaveText('SKU-02')
    }
  })
})

// allureid: b93aebd1-d4df-48b6-adb7-1d587d50a279
test('Д4 · длинный текст, сетка и действия с таблицей', async ({ page, baseURL }) => {
  await eachVersion(page, async version => {
    // Given
    await openTypography(page, baseURL!, version)
    async function expectGrid() {
      const issues = await table(page).evaluate(node => {
        const table = node as HTMLTableElement
        const [groups, titles, totals] = table.tHead!.rows
        const bounds = [...totals.cells].map(cell => cell.getBoundingClientRect())
        const aligned = (cell: HTMLTableCellElement, first: number, last = first) => {
          const box = cell.getBoundingClientRect()
          return Math.abs(box.left - bounds[first].left) <= 1 && Math.abs(box.right - bounds[last].right) <= 1
        }
        let column = 0
        let title = 0
        const errors = [...groups.cells].flatMap(group => {
          const start = column
          column += group.colSpan
          const valid = aligned(group, start, column - 1)
          if (group.rowSpan === 1) {
            for (let i = start; i < column; i++) {
              const cell = titles.cells[title++]
              if (!aligned(cell, i)) return [cell.textContent]
            }
          }
          return valid ? [] : [group.textContent]
        })
        for (const row of table.tBodies[0].rows) {
          for (const [i, cell] of [...row.cells].entries()) {
            if (!aligned(cell, i) || (i > 0 && cell.scrollWidth > cell.clientWidth + 1)) errors.push(cell.textContent)
          }
        }
        return errors.slice(0, 12)
      })
      expect.soft(issues).toEqual([])
    }
    // When
    for (const [width, size] of tableWidths) {
      await page.setViewportSize({ width, height: 900 })
      // Then
      await expectGrid()
      await page.getByRole('button', { name: 'Следующая страница' }).click()
      await expect(rows(page)).toHaveCount(4)
      const last = productRow(page, 23)
      await expect(last.locator('.ue1c-code-pill')).toHaveText(longCode)
      const comment = last.locator('textarea')
      await expect(comment).toHaveValue(hasCommentEditing(version) ? longComment : '')
      await expect.poll(() => comment.evaluate(el => el.scrollHeight - el.clientHeight)).toBeLessThanOrEqual(1)
      await expectTypography(last.locator('td:not(:first-child)'), size, '700', size * 1.45)
      await expectGrid()
      await page.getByRole('button', { name: 'Предыдущая страница' }).click()
    }
    await columnsButton(page).click()
    const tag = columnOption(page, 'Тег')
    await page.locator('.ue1c-column-option').filter({ has: tag }).getByRole('button', { name: 'Выше', exact: true }).click()
    await tag.uncheck()
    await expect(statusHeader(page)).toHaveCount(0)
    await tag.check()
    await expectGrid()
    const commentHeader = table(page).locator('.ue1c-group-row th[data-column-group="comments"]')
    const commentWidth = () => commentHeader.evaluate(node => node.getBoundingClientRect().width)
    if (version.react || version.path === ozonPath) {
      await columnsButton(page).click()
      const handle = commentHeader.getByRole('button', { name: /Изменить ширину.*Комментарии/ })
      const initial = await commentWidth()
      await handle.press('ArrowRight')
      await expect.poll(commentWidth).toBeGreaterThan(initial)
      await columnsButton(page).click()
    }
    const resized = await commentWidth()
    const comments = columnOption(page, 'Комментарии')
    await comments.uncheck()
    await expect(commentHeader).toHaveCount(0)
    await comments.check()
    await expect.poll(commentWidth).toBeCloseTo(resized, 0)
    const index = await statusHeader(page).evaluate(el => (el as HTMLTableCellElement).cellIndex)
    await tag.uncheck()
    await page.reload()
    await expect(totals(page)).toContainText('Итого · 24')
    await expect(statusHeader(page)).toHaveCount(0)
    await columnsButton(page).click()
    await columnOption(page, 'Тег').check()
    expect(await statusHeader(page).evaluate(el => (el as HTMLTableCellElement).cellIndex)).toBe(index)
    await expect.poll(commentWidth).toBeCloseTo(resized, 0)
    await expectGrid()
  })
})

async function expectNoMarkers(scope: Locator, label: string) {
  const values = await scope.evaluateAll(elements => elements.map(el => {
    const text = document.createRange()
    text.selectNodeContents(el)
    return {
      value: el.textContent?.trim(), pseudo: getComputedStyle(el, '::before').content,
      offset: Math.round(text.getBoundingClientRect().left - el.getBoundingClientRect().left),
    }
  }))
  expect.soft(values.filter(({ pseudo, offset }) => pseudo !== 'none' || offset !== 0).slice(0, 4), label).toEqual([])
}

async function checkMarkerTotals(page: Page, row: Locator, expected?: (string | RegExp)[]) {
  const indices = await metricValues(row).evaluateAll(elements => elements.map(el =>
    (el.closest('td') as HTMLTableCellElement).cellIndex))
  expect(indices).toHaveLength(4)
  for (const [i, index] of indices.entries()) {
    const cell = totals(page).locator('th').nth(index)
    if (expected) await expect(cell).toContainText(expected[i])
    await expect(cell).toHaveCSS('font-weight', '700')
    expect(await cell.evaluate(el => getComputedStyle(el, '::before').content)).toBe('none')
  }
  await expectNoMarkers(metricValues(totals(page)), 'Итого')
}

// allureid: 382335c4-db59-451c-bdb7-0e2fd0e10356
test('круги ДРР и квадраты остатков отсутствуют в строках и итогах', async ({ page, baseURL }) => {
  await eachVersion(page, async version => {
    // Given
    await open(page, baseURL!, version, ['GOOD', 'SHORT1', 'SHORT5', 'OVER'], undefined, markerSamples)
    await expect(totals(page)).toContainText('Итого · 4')
    for (const width of [1125, 390]) {
      // When
      await page.setViewportSize({ width, height: 900 })
      await metricValues(productRow(page, 0)).last().evaluate(el => el.scrollIntoView({ block: 'nearest', inline: 'end' }))
      // Then
      for (const [i, { drr, quantities }] of markerSamples.entries()) {
        const row = productRow(page, i)
        const percent = drr == null ? '—' : new RegExp(`^${drr}(?:,00)?%$`)
        await expect(row.locator('.ue1c-drr')).toHaveText(percent)
        await expect(row.locator('.ue1c-stock-channel')).toHaveText(quantities.map(value => String(value ?? '—')))
        await expect(row.locator('.ue1c-drr')).toHaveCSS('font-weight', '700')
        await expect(row.locator('.ue1c-stock-channel').first()).toHaveCSS('font-weight', '700')
        await expectNoMarkers(metricValues(row), `${version.name}, ${width} px, SKU-${i + 1}`)
      }
      const inbound = productRow(page, 0).locator('td').filter({ hasText: /^≥ 5(?: \*)?$/ })
      await expect(inbound).toBeVisible()
      expect(await inbound.evaluate(cell => cell.getAttribute('title') || cell.querySelector('[title]')?.getAttribute('title')))
        .toMatch(/поставок|поставк[аи]/i)
      await checkMarkerTotals(page, productRow(page, 0), [/13,67%/, '8', '45', '8'])
    }
  })
})

// allureid: 00221050-e944-46dd-8677-3ba0ede53bb7
test('маркеры таблицы не возвращаются после действий с выдачей', async ({ page, baseURL }) => {
  await eachVersion(page, async version => {
    // Given
    await page.setViewportSize({ width: 1125, height: 900 })
    await open(page, baseURL!, version, Array.from({ length: 24 }, () => 'GOOD'), undefined, markerSamples)
    await expect(totals(page)).toContainText('Итого · 24')
    // When
    await page.getByRole('button', { name: 'Следующая страница' }).click()
    // Then
    await expect(rows(page)).toHaveCount(4)
    await expect(productRow(page, 20).locator('.ue1c-stock-channel')).toHaveText(['6', '42', '—'])
    await expectNoMarkers(metricValues(rows(page)), `${version.name}, страница 2`)
    await checkMarkerTotals(page, rows(page).first())
    await page.getByRole('button', { name: 'Предыдущая страница' }).click()

    const fbo = page.getByRole('columnheader', { name: /^FBO\b/ })
    if (version.react) await fbo.getByRole('button', { name: 'Сортировка · FBO', exact: true }).click()
    else {
      const filter = fbo.getByRole('button', { name: 'Фильтр по столбцу' })
      await filter.evaluate(async el => {
        el.scrollIntoView({ inline: 'center', block: 'nearest' })
        await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))
      })
      await filter.click()
      await page.locator('.tf-popover:visible .tf-sort-btn[data-dir="desc"]').click()
    }
    const listed = (await rows(page).locator('.ue1c-stock-channel.is-fbo').allTextContents())
      .map(value => value.trim()).filter(value => value !== '—').map(Number)
    expect(listed).toContain(42)
    expect(listed).toEqual(listed.slice().sort((a, b) => b - a))

    await page.getByRole('combobox', { name: 'Магазин' }).selectOption('rimili')
    await expect(totals(page)).toContainText('Итого · 12')
    const articles = await nameCell(rows(page)).allTextContents()
    expect(articles.map(value => value.trim()).sort()).toEqual(
      Array.from({ length: 12 }, (_, i) => `SKU-${String(2 * i + 1).padStart(2, '0')}`))
    const fboIndex = () => rows(page).locator('.ue1c-stock-channel.is-fbo').first().evaluate(el =>
      (el.closest('td') as HTMLTableCellElement).cellIndex)
    const before = await fboIndex()
    const columns = page.getByRole('button', { name: 'Колонки' })
    await columns.click()
    const group = page.locator('.ue1c-column-option').filter({ has: page.getByRole('checkbox', { name: 'Остатки', exact: true }) })
    await group.getByRole('button', { name: 'Выше', exact: true }).click()
    expect(await fboIndex()).toBeLessThan(before)
    await expectNoMarkers(metricValues(rows(page)), `${version.name}, после перестановки`)
    const enabled = group.getByRole('checkbox', { name: 'Остатки', exact: true })
    await enabled.uncheck()
    await expect(rows(page).locator('.ue1c-stock-channel')).toHaveCount(0)
    await enabled.check()
    await columns.click()
    await expect(productRow(page, 0).locator('.ue1c-stock-channel')).toHaveText(['6', '42', '—'])
    await expectNoMarkers(metricValues(rows(page)), `${version.name}, после включения`)
    await checkMarkerTotals(page, rows(page).first())
  })
})
