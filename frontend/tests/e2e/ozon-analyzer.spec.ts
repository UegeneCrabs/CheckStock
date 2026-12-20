import { readFile } from 'node:fs/promises'
import { expect, test } from '@playwright/test'
import type { Page, Route } from '@playwright/test'

const analyzer = '/analytics/ozon/analyzer'
const proxy = '/static/checkstock-ui/api/analytics/ozon'
const monday = '2026-12-14'
const today = '2026-12-16'
const clock = new Date(today + 'T09:00:00Z')
const firstStore = 'test-ozon'
const secondStore = 'test-ozon-2'
const storeNames = ['Озон Первый', 'Озон Второй']
const title = 'Термокружка QA'
const otherTitle = 'Термокружка второго кабинета'

function day(week: string, offset: number) {
  const date = new Date(week + 'T00:00:00Z')
  date.setUTCDate(date.getUTCDate() + offset)
  return date.toISOString().slice(0, 10)
}

function product(index = 1, extra: Record<string, unknown> = {}) {
  const store = index === 2 ? secondStore : firstStore
  const name = index === 1 ? title : index === 2 ? otherTitle : 'Товар ' + index
  const article = index <= 2 ? 'QA / 16' : 'QA / SKU ' + index
  return {
    metricIdentity: 'fullArticle', id: store + ':' + article, store_slug: store, marketplace: 'OZON',
    metric_key: article, project: store === firstStore ? storeNames[0] : storeNames[1],
    article, name, barcode: '4601000' + index, barcodes: ['4601000' + index, '4602000' + index],
    manager: 'Менеджер', category: '', code: '', image: '', is_new: index === 1,
    week: [0, null, index, 4, 5, 6, 7], dayGoal: 2, goal: 14, fact: index * 1000, plan: 3000,
    forecast: null, roi: -3, currentRoi: index === 1 ? -5 : 6,
    notes: Array.from({ length: 7 }, () => []), noteHistory: [],
    field_issues: [], quality: {}, coverage: {}, weights: {},
    ...extra,
  }
}

function dataset(week: string, rows = [product(), product(2)], extra: Record<string, unknown> = {}) {
  return {
    ok: true, rows, week: Array.from({ length: 7 }, (_, index) => day(week, index)),
    traffic_days: Array.from({ length: 4 }, (_, index) => day(today, index - 3)),
    today, anchor: week, period_from: week, period_to: day(week, 6),
    previous_from: day(week, -7), previous_to: day(week, -1), stockPreviousFrom: day(monday, -7),
    stockPreviousTo: day(monday, -1), turnover_day: today, coefficient_hour: 12,
    coefficient_valid_until: today + 'T13:00:00+03:00', loaded_at: clock.toISOString(), ...extra,
  }
}

function getWeek(route: Route) {
  return new URL(route.request().url()).searchParams.get('week') ?? ''
}

function serve(page: Page, response: (week: string, route: Route) => unknown = week => dataset(week)) {
  return page.route('**' + proxy + '/analyzer?*', async route => {
    const body = await response(getWeek(route), route)
    if (body !== undefined) await route.fulfill({ json: body }).catch(() => undefined)
  })
}

const table = (page: Page) => page.getByRole('table', { name: 'Анализатор товаров Ozon', exact: true })
const summary = (page: Page) => page.getByRole('table', { name: 'Товарооборот по магазинам' })
const products = (page: Page) => table(page).locator('tbody tr')
const card = (page: Page) => page.getByRole('dialog', { name: 'Карточка товара' })
const settings = (page: Page) => page.getByRole('dialog', { name: 'Почасовой прогноз' })
const prevWeek = (page: Page) => page.getByRole('button', { name: 'Предыдущая неделя' })
const nextWeek = (page: Page) => page.getByRole('button', { name: 'Следующая неделя' })
const exportButton = (page: Page) => page.getByRole('button', { name: 'Экспорт', exact: true })
const columns = (page: Page) => page.getByRole('button', { name: 'Колонки', exact: true })
const productLink = (page: Page, name = title) => table(page).getByRole('button', { name, exact: true })
const search = (page: Page) => page.getByRole('searchbox', { name: 'Поиск товаров' })
const filters = (page: Page, name: string) => table(page).getByRole('button', { name: 'Фильтр и сортировка: ' + name })

function deferred() {
  let release!: () => void
  const wait = new Promise<void>(resolve => { release = resolve })
  return { wait, release }
}

async function assumeAssignedUser(page: Page) {
  await page.route('**/api/auth/session', route => route.fulfill({
    json: { id: 2, full_name: 'Пользователь A', first_store_slug: firstStore },
  }))
  await page.route('**/static/checkstock-ui/api/ui/feature-toggles', route => route.fulfill({
    json: { toggles: [{ key: 'redirect_ozon_economics_to_react', enabled: true }] },
  }))
}

async function serveStores(page: Page, stores = [
  { slug: firstStore, name: storeNames[0], marketplaces: ['OZON'] },
  { slug: secondStore, name: storeNames[1], marketplaces: ['OZON'] },
]) {
  await page.route('**/static/checkstock-ui/api/ui/context', route => route.fulfill({
    json: { economics_preview: false, stores },
  }))
}

test.beforeEach(async ({ page }) => {
  await page.clock.setFixedTime(clock)
  await assumeAssignedUser(page)
  await serveStores(page)
})

// allureid: 32779d33-7394-44b6-8bb4-c879b1568ea7
test('AX01 показывает дни, магазинные итоги и качество известных и неизвестных значений', async ({ page }) => {
  // Given
  const gate = deferred()
  await serve(page, async week => {
    await gate.wait
    return dataset(week, [product(1, {
      quality: { fact: { complete: false, stale: true, reasons: ['partial'] } },
      field_issues: [{ field: 'day1', reason: 'missing_source' }],
    }), product(2)])
  })

  // When
  await page.goto(analyzer)
  await expect(page.getByText(/Загрузка данных за/)).toBeVisible()
  gate.release()

  // Then
  await expect(page.getByText('14.12–20.12 2026', { exact: true })).toBeVisible()
  for (let index = 14; index <= 20; index++) {
    await expect(table(page).getByRole('columnheader', { name: new RegExp('^Заказы .*' + index + '\\.12') })).toBeVisible()
  }
  const firstProduct = products(page).filter({ has: page.getByRole('button', { name: title, exact: true }) })
  await expect(firstProduct.getByRole('cell', { name: '0', exact: true }).first()).toBeVisible()
  await expect(firstProduct.locator('[title*="Нет подтверждённых данных источника"]').getByText('—', { exact: true }).first()).toBeVisible()
  await expect(firstProduct.locator('[title*="Известна только часть данных"]').getByText(/сохранённые данные/)).toBeVisible()
  await expect(summary(page).getByRole('row', { name: /Озон Первый .*1\D000/ })).toBeVisible()
  await expect(summary(page).getByRole('row', { name: /Озон Второй .*2\D000/ })).toBeVisible()
  await expect(table(page).getByRole('row', { name: /Итого · 2/ })).toContainText(/3\D000/)
  await page.getByRole('button', { name: 'Свернуть до общего итога' }).click()
  await expect(summary(page).getByRole('row', { name: /Все магазины .*3\D000/ })).toBeVisible()
  await expect(summary(page).getByRole('rowheader', { name: storeNames[0] })).toHaveCount(0)
})

// allureid: 54efcba1-a22c-4cb6-814a-2ad6efa959be
test('AX02 показывает пустую неделю и недоступность пагинации и экспорта', async ({ page }) => {
  // Given
  await serve(page, week => dataset(week, []))

  // When
  await page.goto(analyzer)

  // Then
  await expect(page.getByText('Товары не найдены', { exact: true })).toBeVisible()
  await expect(page.getByText('Показано 0 товаров', { exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Предыдущая страница' })).toBeDisabled()
  await expect(page.getByRole('button', { name: 'Следующая страница' })).toBeDisabled()
  await expect(exportButton(page)).toBeDisabled()
})

// allureid: 2e34b532-0847-4759-8d16-9ed4452f4168
test('AX03 меняет недельные заказы, сохраняя сегодняшний факт', async ({ page }) => {
  // Given
  const weeks: string[] = []
  await serve(page, week => {
    weeks.push(week)
    return dataset(week, [product(1, { week: [week === monday ? 11 : 91] })])
  })
  await page.goto(analyzer)
  await productLink(page).click()
  await expect(card(page)).toBeVisible()
  await expect(nextWeek(page)).toBeDisabled()

  // When
  await prevWeek(page).click()

  // Then
  await expect(page.getByText('07.12–13.12 2026', { exact: true })).toBeVisible()
  await expect(table(page).getByRole('columnheader', { name: /^Заказы .*07\.12/ })).toBeVisible()
  await expect(table(page).getByRole('columnheader', { name: /^Заказы .*13\.12/ })).toBeVisible()
  await expect(card(page)).toHaveCount(0)
  await expect(products(page).first().getByRole('cell', { name: '91', exact: true })).toBeVisible()
  await expect(summary(page).getByRole('row', { name: /Озон Первый .*1\D000/ })).toBeVisible()
  await nextWeek(page).click()
  await expect(products(page).first().getByRole('cell', { name: '11', exact: true })).toBeVisible()
  await expect(nextWeek(page)).toBeDisabled()
  expect(weeks).toEqual([monday, '2026-12-07', monday])
})

// allureid: a3a69a03-44e0-4fae-8df2-423175a92320
test('AX04 оставляет ранее полученную неделю и повторяет запрос после ошибки', async ({ page }) => {
  // Given
  const gate = deferred()
  let attempts = 0
  await serve(page, async (week, route) => {
    if (week === monday) return dataset(week)
    if (++attempts > 1) return dataset(week, [product(1, { name: 'Прошлая неделя' })])
    await gate.wait
    await route.fulfill({ status: 500, json: { detail: 'write_failed' } })
  })
  await page.goto(analyzer)
  await expect(productLink(page)).toBeVisible()

  // When
  await prevWeek(page).click()
  await expect(page.getByText(/Загрузка данных за 07.12/)).toBeVisible()
  await expect(exportButton(page)).toBeDisabled()
  gate.release()

  // Then
  await expect(page.getByRole('alert')).toContainText(/ранее загруженная неделя/)
  await expect(productLink(page)).toBeVisible()
  await page.getByRole('button', { name: 'Повторить' }).click()
  await expect(productLink(page, 'Прошлая неделя')).toBeVisible()
  expect(attempts).toBe(2)
})

// allureid: e56acac7-9509-41b0-9402-ff4feba3874c
test('AX05 завершившийся поздним ответ не меняет последний выбор недели', async ({ page }) => {
  // Given
  const delayed = deferred()
  const started = deferred()
  const finished = deferred()
  await serve(page, async (week, route) => {
    if (week === monday) return dataset(week)
    if (week !== '2026-12-07') return dataset(week, [product(1, { name: 'Второй выбор' })])
    started.release()
    await delayed.wait
    await route.fulfill({ json: dataset(week, [product(1, { name: 'Первый выбор' })]) }).catch(() => undefined)
    finished.release()
  })
  await page.goto(analyzer)
  await expect(productLink(page)).toBeVisible()

  // When
  await prevWeek(page).click()
  await started.wait
  await prevWeek(page).click()
  await expect(productLink(page, 'Второй выбор')).toBeVisible()
  delayed.release()
  await finished.wait

  // Then
  await expect(page.getByText('30.11–06.12 2026', { exact: true })).toBeVisible()
  await expect(table(page).getByRole('columnheader', { name: /^Заказы .*30\.11/ })).toBeVisible()
  await expect(productLink(page, 'Второй выбор')).toBeVisible()
  await expect(productLink(page, 'Первый выбор')).toHaveCount(0)
})

// allureid: 2309769b-3c7d-4e12-aca2-cd59a0f2281e
test('AX06 ищет по названию, полному артикулу и каждому баркоду', async ({ page }) => {
  // Given
  await serve(page, week => dataset(week, [
    product(1, { barcodes: ['46010001', '46010002'] }),
    product(2, { name: 'Чехол', article: 'QA / 19', barcode: '46011111', barcodes: ['46011111'] }),
  ]))
  await page.goto(analyzer)

  // When / Then
  for (const query of [' термокружка ', 'QA / 16', '46010001', '46010002']) {
    await search(page).fill(query)
    await expect(products(page)).toHaveCount(1)
    await expect(productLink(page)).toBeVisible()
  }
  await search(page).fill('точно не найдено')
  await expect(page.getByText('Товары не найдены', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Сбросить фильтры' }).click()
  await expect(products(page)).toHaveCount(2)
})

// allureid: 76550613-b0a2-4fc9-8069-425296ab493f
test('AX07 пересекает сегмент, цвет ROI и значения колонки', async ({ page }) => {
  // Given
  await serve(page, week => dataset(week, [
    product(),
    product(2, { currentRoi: -2 }),
    product(3, { is_new: true, currentRoi: 5 }),
    product(4, { is_new: true, currentRoi: null }),
  ]))
  await page.goto(analyzer)

  // When / Then
  await page.getByRole('button', { name: 'В минус' }).click()
  await expect(products(page)).toHaveCount(2)
  await expect(productLink(page, otherTitle)).toBeVisible()
  await page.getByRole('button', { name: 'Новинки' }).click()
  await expect(products(page)).toHaveCount(3)
  await page.getByLabel('Столбец для фильтра по цвету').selectOption({ label: 'ROI сейчас' })
  await page.getByLabel('Фильтр по цвету').selectOption('red')
  await filters(page, 'Проект').click()
  await page.getByRole('button', { name: 'Снять все', exact: true }).click()
  await page.getByRole('checkbox', { name: storeNames[0] }).check()
  await page.getByRole('button', { name: 'Применить', exact: true }).click()
  await expect(products(page)).toHaveCount(1)
  await expect(productLink(page)).toBeVisible()
  await expect(summary(page)).toContainText(/1\D000/)
  await filters(page, 'Проект').click()
  await page.getByRole('checkbox', { name: storeNames[0] }).uncheck()
  await page.getByRole('button', { name: 'Применить', exact: true }).click()
  await expect(page.getByText('Товары не найдены', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Сбросить фильтры' }).click()
  await expect(products(page)).toHaveCount(4)
})

// allureid: e03ad2d9-2449-4780-a716-c0cf23329fb4
test('AX08 сортирует числа, оставляет неизвестное последним и считает итоги по всей выборке', async ({ page }) => {
  // Given
  await serve(page, week => dataset(week, Array.from({ length: 55 }, (_, index) =>
    product(index + 1, { fact: index < 54 ? 54 - index : null }),
  )))
  await page.goto(analyzer)
  await expect(products(page)).toHaveCount(20)

  // When
  await page.getByRole('button', { name: 'Следующая страница' }).click()
  await expect(page.getByText('Показано 21–40 из 55 товаров')).toBeVisible()
  await filters(page, 'ТО сегодня, ₽').click()
  await page.getByRole('button', { name: 'По возрастанию' }).click()

  // Then
  await expect(page.getByText('Показано 1–20 из 55 товаров')).toBeVisible()
  await expect(products(page).first()).toContainText('Товар 54')
  await filters(page, 'ТО сегодня, ₽').click()
  await page.getByRole('button', { name: 'По убыванию' }).click()
  await expect(products(page).first()).toContainText(title)
  await page.getByLabel('Товаров на странице').selectOption('50')
  await expect(products(page)).toHaveCount(50)
  await page.getByLabel('Товаров на странице').selectOption('100')
  await expect(products(page)).toHaveCount(55)
  await expect(products(page).last()).toContainText('Товар 55')
  await expect(productLink(page, otherTitle)).toBeVisible()
  await expect(products(page).getByRole('button', { name: /^Товар \d+$|^Термокружка/ })).toHaveText([
    title, otherTitle, ...Array.from({ length: 53 }, (_, index) => 'Товар ' + (index + 3)),
  ])
  await expect(table(page).getByRole('row', { name: /Итого · 55/ })).toContainText(/1\D485/)
})

// allureid: 227cd003-b09b-484b-8193-97b0b2d33c13
test('AX09 восстанавливает сохранённый вид таблицы и позволяет показать все колонки', async ({ page }) => {
  // Given
  await serve(page)
  await page.goto(analyzer)
  await expect(productLink(page)).toBeVisible()

  // When
  await columns(page).click()
  await page.getByLabel('Компактные строки', { exact: true }).check()
  await page.getByLabel('Отдельные столбцы товара', { exact: true }).check()
  await page.getByLabel('Цены и план', { exact: true }).uncheck()
  await page.getByRole('checkbox', { name: 'ТО сегодня, ₽', exact: true }).uncheck()
  await page.getByRole('button', { name: 'Готово' }).click()
  await page.reload()
  await expect(productLink(page)).toBeVisible()
  await columns(page).click()

  // Then
  await expect(page.getByLabel('Компактные строки', { exact: true })).toBeChecked()
  await expect(page.getByLabel('Отдельные столбцы товара', { exact: true })).toBeChecked()
  await expect(table(page).getByRole('columnheader', { name: /^BARCODE/ })).toBeVisible()
  await expect(table(page).getByRole('columnheader', { name: /^ТО сегодня, ₽/ })).toHaveCount(0)
  await expect(table(page).getByRole('columnheader', { name: 'Цены и план', exact: true })).toHaveCount(0)
  await page.getByRole('button', { name: 'Показать все' }).click()
  await expect(table(page).getByRole('columnheader', { name: /^ТО сегодня, ₽/ })).toBeVisible()
  await expect(table(page).getByRole('columnheader', { name: 'Цены и план', exact: true })).toBeVisible()
})

// allureid: d15db84e-4ea2-41db-a995-0d3d258f4cdf
test('AX10 экспортирует все подходящие товары с BOM, качеством и безопасным текстом', async ({ page }) => {
  // Given
  const marker = 'QA; "много\nстрок"'
  await serve(page, week => dataset(week, Array.from({ length: 25 }, (_, index) =>
    product(index + 1, {
      name: index === 0 ? marker : 'QA Товар ' + index,
      manager: index === 0 ? '=1+2' : 'Менеджер',
      fact: index === 1 ? null : index,
      currentRoi: index === 0 ? -5 : 6,
      is_new: index < 23,
      quality: index === 0 ? { fact: { complete: false, stale: false, reasons: ['partial'] } } : {},
    }),
  )))
  await page.goto(analyzer)
  await page.getByRole('button', { name: 'Новинки' }).click()
  await filters(page, 'ТО сегодня, ₽').click()
  await page.getByRole('button', { name: 'По убыванию' }).click()
  await columns(page).click()
  await page.getByRole('checkbox', { name: 'ТО сегодня, ₽', exact: true }).uncheck()
  await page.getByRole('button', { name: 'Готово' }).click()

  // When
  const downloading = page.waitForEvent('download')
  await exportButton(page).click()
  const download = await downloading
  const path = await download.path()
  const bytes = await readFile(path!)
  const csv = bytes.toString('utf8')
  const [header, ...records] = csv.split('\r\n').map(line =>
    [...line.matchAll(/"((?:""|[^"])*)"(?:;|$)/g)].map(([, cell]) => cell.replaceAll('""', '"')),
  )

  // Then
  expect(download.suggestedFilename()).toBe('ozon-analyzer-2026-12-14.csv')
  expect([...bytes.subarray(0, 3)]).toEqual([0xef, 0xbb, 0xbf])
  expect(csv.split('\r\n')).toHaveLength(24)
  expect(csv.split('\r\n')[0]).toContain('"ТО сегодня, ₽"')
  expect(csv).toContain('"QA; ""много\nстрок"""')
  expect(csv).toContain('"\'=1+2"')
  expect(csv).toMatch(/"-5"/)
  expect(csv).toContain('"0"')
  expect(csv).toMatch(/"";"unknown";"missing_source"/)
  expect(csv).toContain('"partial";"partial"')
  expect(records.map(record => record[header.indexOf('Название')])).toEqual([
    ...Array.from({ length: 21 }, (_, index) => 'QA Товар ' + (22 - index)), marker, 'QA Товар 1',
  ])
})

function note(text: string, extra: Record<string, unknown> = {}) {
  return {
    id: 8, store_slug: firstStore, article: 'QA / 16', action_date: today, note: text,
    user_id: 2, user_name: 'Пользователь A', created_at: clock.toISOString(),
    can_edit: true, updated_at: null, updated_by: null, ...extra,
  }
}

function notesRow(notes: ReturnType<typeof note>[], index = 1, extra: Record<string, unknown> = {}) {
  return product(index, {
    notes: Array.from({ length: 7 }, (_, offset) => notes.filter(record => record.action_date === day(monday, offset))),
    noteHistory: notes, ...extra,
  })
}

const todayCell = (page: Page) => table(page).getByRole('button', { name: /Добавить запись .*Термокружка QA/ })
const noteField = (page: Page) => card(page).getByRole('textbox', { name: 'Текст заметки' })
const saveNote = (page: Page) => card(page).getByRole('button', { name: 'Сохранить', exact: true })
const noteHistory = (page: Page) => card(page).getByRole('article')

// allureid: 07fbd3f0-c622-4aaf-bf60-a9e6eb645b7d
test('AX11 открывает тот же полный артикул в правильном кабинете и выбранный день', async ({ page, context, baseURL }) => {
  // Given
  await context.grantPermissions(['clipboard-read', 'clipboard-write'], { origin: baseURL })
  const photo = 'https://example.test/ozon-analyzer-fixture.gif'
  await page.route(photo, route => route.fulfill({
    contentType: 'image/gif',
    body: Buffer.from('R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7', 'base64'),
  }))
  await serve(page, week => dataset(week, [product(), notesRow([
    note('Заметка второго кабинета', { store_slug: secondStore }),
  ], 2, {
    image: photo, barcode: '46001234',
    week: [22, 23, 24, 25, 26, 27, 28],
  })]))
  await page.goto(analyzer)

  // When
  await productLink(page, otherTitle).click()

  // Then
  await expect(card(page).getByText(otherTitle, { exact: true })).toBeVisible()
  await expect(card(page)).toContainText(storeNames[1])
  await expect(card(page)).toContainText('46001234')
  await expect(card(page).getByRole('img', { name: otherTitle })).toBeVisible()
  await card(page).getByText('Показатели и заказы за неделю', { exact: true }).click()
  const dailyOrders = card(page).getByRole('list', { name: 'Заказы по дням' })
  for (let count = 22; count <= 28; count++) await expect(dailyOrders.getByText(String(count), { exact: true })).toBeVisible()
  await card(page).getByRole('button', { name: /Копировать артикул/ }).click()
  await expect.poll(() => page.evaluate(() => navigator.clipboard.readText())).toBe('QA / 16')
  await page.getByRole('button', { name: 'Закрыть карточку' }).click()
  await table(page).getByRole('button', { name: /Записи .*Термокружка второго кабинета/ }).click()
  await expect(noteHistory(page).getByText('Заметка второго кабинета', { exact: true })).toBeVisible()
  await expect(noteHistory(page)).toHaveAttribute('aria-current', 'date')
  await page.keyboard.press('Escape')
  await expect(card(page)).toHaveCount(0)
})

// allureid: 9026e203-c093-459e-b902-45853aae70b0
test('AX12 сохраняет одну заметку с московской датой и повторно читает её', async ({ page }) => {
  // Given
  let notes: ReturnType<typeof note>[] = []
  await serve(page, week => dataset(week, [notesRow(notes)]))
  await page.route('**' + proxy + '/analyzer/notes', route => {
    const body = route.request().postDataJSON()
    expect(body).toEqual({ store: firstStore, article: 'QA / 16', day: today, note: 'Проверить поставку' })
    notes = [note(body.note)]
    return route.fulfill({ json: { ok: true, note: notes[0] } })
  })
  await page.goto(analyzer)

  // When
  await todayCell(page).click()
  await card(page).getByRole('button', { name: 'Новая запись' }).click()
  await noteField(page).fill('  Проверить поставку  ')
  await saveNote(page).click()

  // Then
  await expect(noteHistory(page).getByText('Проверить поставку', { exact: true })).toBeVisible()
  await expect(card(page)).toContainText(/Пользователь A.*16\.12\.2026|16\.12\.2026.*Пользователь A/)
  await expect(table(page).getByText('Проверить поставку', { exact: true })).toBeVisible()
  await page.reload()
  await productLink(page).click()
  await expect(noteHistory(page).getByText('Проверить поставку', { exact: true })).toHaveCount(1)
})

// allureid: 49a91019-bda5-4572-b7f3-0eb3e6d837f5
test('AX13 сохраняет правку записи и открывает вчерашний текст для чтения', async ({ page }) => {
  // Given
  const yesterday = note('Вчерашняя запись', { id: 7, action_date: '2026-12-15', can_edit: false })
  let current = note('Первый текст')
  await serve(page, week => dataset(week, [notesRow([current, yesterday])]))
  await page.route('**' + proxy + '/analyzer/notes/8', route => {
    const body = route.request().postDataJSON()
    expect(body).toEqual({ previous_note: 'Первый текст', note: 'Обновлённый текст' })
    current = note(body.note, { updated_by: 'Пользователь A', updated_at: clock.toISOString() })
    return route.fulfill({ json: { ok: true, note: current } })
  })
  await page.goto(analyzer)

  // When
  await productLink(page).click()
  await card(page).getByRole('button', { name: 'Изменить' }).click()
  await noteField(page).fill(' ')
  await expect(saveNote(page)).toBeDisabled()
  await noteField(page).fill('Обновлённый текст')
  await saveNote(page).click()

  // Then
  await expect(noteHistory(page).getByText('Обновлённый текст', { exact: true })).toHaveCount(1)
  await expect(card(page).getByText(/Изменено/)).toBeVisible()
  await expect(card(page).getByText('Первый текст', { exact: true })).toHaveCount(0)
  await page.reload()
  await table(page).getByRole('button', { name: /Записи .*Вт.*Термокружка QA/i }).click()
  await expect(card(page).getByText('Вчерашняя запись', { exact: true })).toBeVisible()
  await expect(card(page).getByRole('button', { name: 'Изменить' })).toHaveCount(0)
  await expect(saveNote(page)).toHaveCount(0)
})

// allureid: 66945ce8-7109-4bf4-a0e3-e7e6aa861cb0
test('AX14 при конфликте сохраняет черновик, на сервере доступна новая версия', async ({ page, context }) => {
  // Given
  let current = note('v1')
  await serve(page, week => dataset(week, [notesRow([current])]))
  await page.route('**' + proxy + '/analyzer/notes/8', route =>
    route.fulfill({ status: 409, json: { detail: 'conflict' } }),
  )
  await page.goto(analyzer)
  await productLink(page).click()
  await card(page).getByRole('button', { name: 'Изменить' }).click()
  current = note('v2')

  // When
  await noteField(page).fill('v3')
  await saveNote(page).click()

  // Then
  await expect(card(page).getByRole('alert')).toContainText(/Данные изменились/)
  await expect(noteField(page)).toHaveValue('v3')
  const second = await context.newPage()
  await serve(second, week => dataset(week, [notesRow([current])]))
  await assumeAssignedUser(second)
  await second.clock.setFixedTime(clock)
  await second.goto(page.url())
  await productLink(second).click()
  await expect(noteHistory(second).getByText('v2', { exact: true })).toBeVisible()
})

function forecast(value: number | null, revision: number) {
  return {
    revision,
    hourly_d_coefficients: Array.from({ length: 24 }, (_, hour) => ({ hour, value: hour === 12 ? value : null })),
  }
}

const openSettings = (page: Page) => page.getByRole('button', { name: 'Коэффициенты D', exact: true })
const coefficient = (page: Page) => settings(page).getByLabel('Коэффициент 12:00')
const saveSettings = (page: Page) => settings(page).getByRole('button', { name: 'Сохранить', exact: true })
const reloadSettings = (page: Page) => settings(page).getByRole('button', { name: 'Загрузить сохранённую версию' })

// allureid: 2913a153-cb30-4045-aa04-e2191331ebf0
test('AX15 сохраняет десятичный D, ноль и пустое значение только для выбранного магазина', async ({ page }) => {
  // Given
  let first = forecast(null, 0)
  await serve(page, week => {
    const stored = first.hourly_d_coefficients[12].value
    return dataset(week, [product(1, { forecast: stored === null ? null : stored * 1000 }), product(2)])
  })
  await page.route('**' + proxy + '/settings/*', route => {
    const store = route.request().url().split('/').at(-1)
    if (route.request().method() === 'GET') return route.fulfill({ json: store === firstStore ? first : forecast(2, 4) })
    expect(store).toBe(firstStore)
    const sent = route.request().postDataJSON()
    expect(sent.revision).toBe(first.revision)
    expect(sent.hourly_d_coefficients).toHaveLength(24)
    first = forecast(sent.hourly_d_coefficients[12].value, sent.revision + 1)
    return route.fulfill({ json: first })
  })
  await page.goto(analyzer)

  // When / Then
  for (const [input, stored, prediction] of [['1,5', 1.5, /1\D500/], ['0', 0, /^0$/], ['', null, /^—$/]] as const) {
    await openSettings(page).click()
    await expect(settings(page).locator('input')).toHaveCount(24)
    await coefficient(page).fill(input)
    await saveSettings(page).click()
    await expect.poll(() => first.hourly_d_coefficients[12].value).toBe(stored)
    await expect(summary(page).getByRole('row', { name: /Озон Первый/ }).getByRole('cell').nth(2)).toHaveText(prediction)
    await settings(page).getByRole('button', { name: 'Закрыть', exact: true }).click()
  }
  await openSettings(page).click()
  await expect(coefficient(page)).toHaveValue('')
  await settings(page).getByLabel('Магазин', { exact: true }).selectOption(secondStore)
  await expect(coefficient(page)).toHaveValue('2')
})

// allureid: ebdc98fb-5c38-45f9-8220-b465b9bf4bc1
test('AX16 конфликт версии сохраняет ввод до явной загрузки настроек', async ({ page }) => {
  // Given
  let current = forecast(1, 0)
  await serve(page)
  await page.route('**' + proxy + '/settings/*', route => route.request().method() === 'GET'
    ? route.fulfill({ json: current })
    : route.fulfill({ status: 409, json: { detail: 'conflict' } }),
  )
  await page.goto(analyzer)
  await openSettings(page).click()
  await expect(coefficient(page)).toHaveValue('1')
  current = forecast(2, 1)

  // When
  await coefficient(page).fill('1,5')
  await saveSettings(page).click()

  // Then
  await expect(settings(page).getByRole('alert')).toContainText(/Данные изменились/)
  await expect(coefficient(page)).toHaveValue('1,5')
  await reloadSettings(page).click()
  await expect(coefficient(page)).toHaveValue('2')
})

// allureid: 148e5a90-397a-443a-9c5b-1b6586b0d6e0
test('AX18 отличает ошибку первого чтения от пустых данных и повторяет запрос той же недели', async ({ page }) => {
  // Given
  const requests: string[] = []
  await serve(page, async (week, route) => {
    requests.push(week)
    if (requests.length > 1) return dataset(week)
    await route.fulfill({ status: 500, json: { detail: 'source_error' } })
  })

  // When
  await page.goto(analyzer)

  // Then
  await expect(page.getByRole('alert')).toContainText(/Не удалось/)
  await expect(page.getByText('Товары не найдены', { exact: true })).toHaveCount(0)
  await page.getByRole('button', { name: 'Повторить' }).click()
  await expect(productLink(page)).toBeVisible()
  expect(requests).toEqual([monday, monday])
})

// allureid: 2c1946a6-8611-418c-886d-5435031de2ab
test('AX19 восстанавливается после ошибки первого чтения коэффициентов', async ({ page }) => {
  // Given
  let attempts = 0
  await serveStores(page, [{ slug: firstStore, name: storeNames[0], marketplaces: ['OZON'] }])
  await serve(page, week => dataset(week, [product()]))
  await page.route('**' + proxy + '/settings/*', route => ++attempts === 1
    ? route.fulfill({ status: 500, json: { detail: 'source_error' } })
    : route.fulfill({ json: forecast(2, 1) }),
  )

  // When
  await page.goto(analyzer)
  await openSettings(page).click()

  // Then
  await expect(settings(page).getByRole('alert')).toContainText(/Не удалось/)
  await expect(saveSettings(page)).toBeDisabled()
  await reloadSettings(page).click()
  await expect(settings(page).locator('input')).toHaveCount(24)
  await expect(coefficient(page)).toHaveValue('2')
  await expect(saveSettings(page)).toBeEnabled()
})

// allureid: 66c019b9-d979-4919-b1e9-6a8665636814
test('AX20 обновляет истёкший прогноз без потери черновика заметки', async ({ page }) => {
  // Given
  const weeks: string[] = []
  await page.clock.install({ time: clock })
  await serve(page, week => {
    weeks.push(week)
    const fresh = weeks.length > 1
    return dataset(week, [product(1, { forecast: fresh ? 2000 : 1500 })], {
      coefficient_valid_until: fresh ? today + 'T13:00:00+03:00' : today + 'T12:00:10+03:00',
    })
  })
  await page.goto(analyzer)
  await expect(summary(page).getByRole('row', { name: /Озон Первый/ }).getByRole('cell').nth(2)).toHaveText(/1\D500/)
  await productLink(page).click()
  await card(page).getByRole('button', { name: 'Новая запись' }).click()
  await noteField(page).fill('Черновик заметки')

  // When
  await page.clock.fastForward(11_000)

  // Then
  await expect(summary(page).getByRole('row', { name: /Озон Первый/ }).getByRole('cell').nth(2)).toHaveText(/2\D000/)
  await expect(card(page).getByText(title, { exact: true })).toBeVisible()
  await expect(noteField(page)).toHaveValue('Черновик заметки')
  expect(weeks).toEqual([monday, monday])
})
