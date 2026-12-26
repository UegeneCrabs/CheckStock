import { expect, test } from '@playwright/test'
import type { Browser, Locator, Page, Response } from '@playwright/test'
import { assignToggle, choosePeriod, legacy, login, personalApi, saveAssignments, startSession, stock, yandexFlag } from './redirect-fixtures'

const economics = '/sales/unit-economics-1c/yandex-market'
const api = '/static/checkstock-ui/api/v2' + economics
const marketplaceApi = '/static/checkstock-ui/api/v2/marketplaces/yandex-market'
const catalogApi = marketplaceApi + '/products'
const commentsApi = '/static/checkstock-ui/api/unit-economics-1c/product-comments/YANDEX%20MARKET'
const turnoverApi = marketplaceApi + '/turnover'
const sku = 'ym-e2e-sku'
const item = 'Тестовый товар ЯМ'
const query = '?period_days=14&date_from=2026-10-01&date_to=2026-10-03&tag=a%2Bb&tag=&tag=c'
const hash = '#details'
const adminPath = '/admin/feature-toggles'
const key = yandexFlag
const assignmentApi = '/static/checkstock-ui/api/admin/feature-toggles/' + key
const name = 'Яндекс Маркет'
const placeholder = 'Эта страница появится в будущем'

function assignA(browser: Browser, ui: string) {
  return assignToggle(browser, ui, key, [2])
}

async function saveAssignment(page: Page, flag: Locator, ids: number[]) {
  const response = page.waitForResponse((response) =>
    new URL(response.url()).pathname === assignmentApi && response.request().method() === 'PUT')
  await flag.getByRole('button', { name: /сохранить/i }).click()
  const saved = await response
  expect(saved.status()).toBe(200)
  expect(saved.request().postDataJSON()).toEqual({ enabled_user_ids: ids })
  expect(await saved.json()).toEqual(expect.objectContaining({ key, enabled_user_ids: ids }))
  await expect(flag.getByText('Сохранено', { exact: true })).toBeVisible()
}

async function openEconomicsMenu(page: Page) {
  await page.waitForLoadState('domcontentloaded')
  await expect(page.locator('[data-page-loading]')).toHaveCount(0)
  const menu = page.getByRole('button', { name: 'Юнит-экономика 1С', exact: true })
  await menu.press('Enter')
  await expect(menu).toHaveAttribute('aria-expanded', 'true')
  await page.getByRole('link', { name, exact: true }).click()
}

async function expectReact(page: Page, target: string) {
  await expect(page).toHaveURL(target)
  await expect(page.getByRole('table').getByText(sku, { exact: true })).toBeVisible()
  await expect(page.getByText('Итого · 1', { exact: true })).toBeVisible()
  await expect(page.getByRole('navigation', { name: 'Страницы', exact: true })).toBeVisible()
  await expect(page.getByText(placeholder, { exact: true })).toHaveCount(0)
}

async function expectLegacy(page: Page, target: string) {
  await expect(page).toHaveURL(legacy + target)
  await expect(page.getByRole('region', { name: 'Юнит-экономика Яндекс Маркет', exact: true })).toBeVisible()
}

async function expectSku(page: Page) {
  await expect(page.getByRole('row').filter({ hasText: 'ym-e2e-sku' })).toBeVisible()
}

async function expectCustomPeriod(page: Page) {
  await expect(page.getByRole('textbox', { name: 'Начало периода', exact: true })).toHaveValue('01.10.2026')
  await expect(page.getByRole('textbox', { name: 'Конец периода', exact: true })).toHaveValue('03.10.2026')
}

function isPersonalResponse(response: Response) {
  return new URL(response.url()).pathname === personalApi && response.ok()
}

async function expectPersonalFlag(response: Response, enabled: boolean) {
  expect(await response.json()).toEqual({
    toggles: expect.arrayContaining([expect.objectContaining({ key, enabled })]),
  })
}

function observeDocuments(page: Page) {
  const documents: { url: string; status: number }[] = []
  page.on('response', (response) => {
    const request = response.request()
    if (new URL(response.url()).pathname === economics && request.isNavigationRequest() &&
        request.frame() === page.mainFrame()) {
      documents.push({ url: response.url(), status: response.status() })
    }
  })
  return documents
}

// allureid: acec6444-6a9d-47ab-914e-eb14f7d76f2e
test('администратор назначает флаг ЯМ только A и отзывает назначение', async ({ browser, baseURL, page }) => {
  // Given
  const ui = baseURL!
  const a = await browser.newPage()
  const b = await browser.newPage()
  try {
    await startSession(page, ui, 'admin')
    await saveAssignments(page, key, [])
    for (const [tab, account] of [[a, 'a'], [b, 'b']] as const) {
      await startSession(tab, legacy, account)
      await startSession(tab, ui, account)
    }
    await page.goto(ui + adminPath)
    const flag = page.getByRole('group', { name: 'Юнит-экономика Яндекс Маркета в React', exact: true })
    const employee = flag.getByRole('checkbox', { name: 'Пользователь A (a)' })
    await expect(flag).toHaveCount(1)

    // When
    await employee.check()
    await saveAssignment(page, flag, [2])
    await page.reload()
    await a.goto(legacy + economics)
    await b.goto(legacy + economics)

    // Then
    await expect(employee).toBeChecked()
    await expect(flag.locator('input:checked')).toHaveCount(1)
    await expectReact(a, ui + economics)
    await expectLegacy(b, economics)

    // When
    await employee.uncheck()
    await saveAssignment(page, flag, [])
    await page.reload()
    await a.goto(legacy + economics)

    // Then
    await expect(flag).toHaveCount(1)
    await expect(employee).not.toBeChecked()
    await expect(flag.locator('input:checked')).toHaveCount(0)
    await expectLegacy(a, economics)
    await a.goto(ui + economics, { waitUntil: 'commit' })
    await expectLegacy(a, economics + '?ui=legacy')
  } finally {
    await a.close()
    await b.close()
  }
})

// allureid: 0cce35e4-6675-46b7-bd40-5f09ad6225ff
test('меню FastAPI открывает React для A с рабочими переходами Назад и Вперёд', async ({ browser, baseURL, page }) => {
  // Given
  const ui = baseURL!
  await assignA(browser, ui)
  await startSession(page, ui, 'a')
  await startSession(page, legacy, 'a')

  // When
  await openEconomicsMenu(page)

  // Then
  await expectReact(page, ui + economics)
  await page.goBack()
  await expect(page).toHaveURL(legacy + stock)
  await page.goForward()
  await expectReact(page, ui + economics)
})

// allureid: 657d7a72-2ee2-4a84-989e-9792c9eab460
test('меню FastAPI оставляет B в шаблоне и загружает доступный SKU', async ({ browser, baseURL, page }) => {
  // Given
  await assignA(browser, baseURL!)
  await startSession(page, legacy, 'b')

  // When
  await openEconomicsMenu(page)

  // Then
  await expectLegacy(page, economics)
  await expectSku(page)
})

// allureid: 42160487-718f-41c0-8af0-45f61f5c976c
test('прямой переход FastAPI сохраняет период, query и фрагмент после обновления', async ({ browser, baseURL, page }) => {
  // Given
  const ui = baseURL!
  await assignA(browser, ui)
  await startSession(page, ui, 'a')
  await startSession(page, legacy, 'a')
  const target = economics + query + hash

  // When
  await page.goto(legacy + target)

  // Then
  await expectReact(page, ui + target)
  const rows = await page.getByRole('table').getByRole('row').allTextContents()
  await page.reload()
  await expectReact(page, ui + target)
  expect(await page.getByRole('table').getByRole('row').allTextContents()).toEqual(rows)
  await expect(page.getByRole('combobox', { name: 'Период экономики' })).toHaveText('Свои даты')
  await expectCustomPeriod(page)
  await expect(page.getByRole('columnheader', { name: 'Экономика 2026-10-01 — 2026-10-03' })).toBeVisible()
})

// allureid: 7baff9be-fd79-4f1a-974c-e1d3a4282c8e
test('меню React открывает таблицу ЯМ для A с общей сессией', async ({ browser, baseURL, page }) => {
  // Given
  const ui = baseURL!
  await assignA(browser, ui)
  await startSession(page, ui, 'a')
  let releaseModule!: () => void
  const moduleGate = new Promise<void>(resolve => { releaseModule = resolve })
  await page.route('**/src/yandex-economics/YandexEconomics.tsx*', async route => {
    await moduleGate
    await route.continue()
  })
  const moduleRequest = page.waitForRequest(request => new URL(request.url()).pathname === '/src/yandex-economics/YandexEconomics.tsx')
  const dataReads: string[] = []
  page.on('request', request => {
    const url = new URL(request.url())
    if ([catalogApi, turnoverApi, '/static/checkstock-ui/api/ui/context'].includes(url.pathname) ||
        url.pathname.startsWith(api)) dataReads.push(url.pathname)
  })

  // When
  await openEconomicsMenu(page)
  await moduleRequest

  // Then
  await expect(page.getByRole('table', { name: 'Товары Яндекс Маркета' }).locator('tbody td .economics-skeleton').first()).toBeVisible()
  await expect(page.locator('.ui-route-skeleton, .ue1c-load-state')).toHaveCount(0)
  expect(dataReads).toEqual([])
  releaseModule()
  await expectReact(page, ui + economics)
  const response = page.waitForResponse(value => {
    const url = new URL(value.url())
    return url.pathname === api + '/calculations' && url.searchParams.get('article') === sku
  })
  await page.getByRole('button', { name: item }).click()
  expect((await response).status()).toBe(200)
  await expect(page.getByRole('heading', { name: 'Расчёт чистой прибыли' })).toBeVisible()
})

// allureid: c186807a-1c05-4034-9826-a1faa3d28623
test('таблица и карточка ЯМ используют GET на основном origin без записи', async ({ browser, baseURL, page }) => {
  // Given
  const ui = baseURL!
  const target = ui + economics + query + hash
  await assignA(browser, ui)
  await startSession(page, ui, 'a')
  const readStorage = () => page.evaluate(() => ({
    local: Object.entries(localStorage).sort(),
    session: Object.entries(sessionStorage).sort(),
  }))
  const storage = await readStorage()
  const requests: { method: string; url: URL; type: string }[] = []
  page.on('request', request => requests.push({
    method: request.method(), url: new URL(request.url()), type: request.resourceType(),
  }))

  // When
  await page.goto(target)
  await expectReact(page, target)
  const table = page.getByRole('table')
  await choosePeriod(page, '30')
  await expect(page.getByRole('columnheader', { name: 'Экономика за 30 дней' })).toBeVisible()
  await expect(table.getByRole('textbox', { name: /комментарий/i }).first()).toBeEnabled()
  await table.getByRole('button', { name: item }).click()
  await expect(page.getByRole('button', { name: /сохранить цену/i })).toBeDisabled()
  await page.getByRole('tab', { name: 'Параметры 1С' }).click()
  await expect(page.getByText('Параметры расчёта')).toBeVisible()
  await page.keyboard.press('Escape')

  // Then
  await expect(page).toHaveURL(ui + economics + '?period_days=30&tag=a%2Bb&tag=&tag=c' + hash)
  expect(await readStorage()).toEqual(storage)
  const subject = requests.filter(({ url }) => url.pathname.startsWith(api) || url.pathname.startsWith(marketplaceApi) || url.pathname === commentsApi)
  expect(subject.map(({ url, method }) => [method, url.pathname])).toEqual([
    ['GET', catalogApi], ['GET', turnoverApi], ['GET', api + '/stock'], ['GET', api + '/calculations'], ['GET', commentsApi],
    ['GET', turnoverApi], ['GET', api + '/calculations'], ['GET', api + '/calculations'],
  ])
  expect(subject.at(-1)?.url.searchParams.get('article')).toBe(sku)
  expect(subject.at(-1)?.url.searchParams.get('store')).toBe('rimili')
  expect(subject.at(-1)?.url.searchParams.get('period_days')).toBe('30')
  const reads = ['/api/auth/session', personalApi, '/static/checkstock-ui/api/ui/context', catalogApi, turnoverApi,
    api + '/stock', api + '/calculations', commentsApi]
  for (const { method, url, type } of requests) {
    expect(method, url.href).toBe('GET')
    if (type === 'fetch' || type === 'xhr') {
      expect(url.origin).toBe(legacy)
      expect(reads, url.href).toContain(url.pathname)
    }
  }
})

// allureid: 3e8e53fe-f692-486d-b858-e9fa84015656
test('меню React возвращает B в FastAPI с рабочими переходами Назад и Вперёд', async ({ browser, baseURL, page }) => {
  // Given
  const ui = baseURL!
  await assignA(browser, ui)
  await startSession(page, legacy, 'b')
  await startSession(page, ui, 'b')

  // When
  await openEconomicsMenu(page)

  // Then
  await expectLegacy(page, economics + '?ui=legacy')
  await expectSku(page)
  await page.goBack()
  await expect(page).toHaveURL(ui + stock)
  await page.goForward()
  await expectLegacy(page, economics + '?ui=legacy')
  await expectSku(page)
})

// allureid: 820eaeea-e169-42bf-a9e3-4e6f7359bb78
test('возврат завершается после смены общей сессии A на B через React', async ({ browser, baseURL, page }) => {
  // Given
  const ui = baseURL!
  await assignA(browser, ui)
  await startSession(page, legacy, 'a')
  await startSession(page, ui, 'b')
  const documents = observeDocuments(page)
  const reactUrl = ui + economics + query + '&ui=react&ui=old'
  const target = economics + query + '&ui=legacy'

  // When
  await page.goto(reactUrl + hash, { waitUntil: 'commit' })

  // Then
  await expectLegacy(page, target + hash)
  await expectSku(page)
  await expectCustomPeriod(page)
  expect(documents).toEqual([{ url: reactUrl, status: 200 }, { url: legacy + target, status: 200 }])
})

// allureid: 324a6dcc-5cd7-4d30-ae53-5036a507088a
test('общая сессия A открывает адрес прямого перехода FastAPI в React', async ({ browser, baseURL, page }) => {
  // Given
  const ui = baseURL!
  await assignA(browser, ui)
  await startSession(page, legacy, 'a')
  const target = economics + query + hash

  // When
  const personal = page.waitForResponse(isPersonalResponse)
  await page.goto(legacy + target)
  await expect(page.getByText(placeholder, { exact: true })).toHaveCount(0)

  // Then
  await expectPersonalFlag(await personal, true)
  await expectReact(page, ui + target)
  await expectCustomPeriod(page)
})

// allureid: 1d7a15d5-3608-43f9-9279-5080455911ed
test('вход B в React после выхода A возвращает открытый раздел в шаблон FastAPI', async ({ browser, baseURL, page }) => {
  // Given
  const ui = baseURL!
  await assignA(browser, ui)
  await startSession(page, legacy, 'a')

  // When
  await page.goto(legacy + economics + query + hash)
  await expectReact(page, ui + economics + query + hash)
  await page.getByRole('button', { name: 'Выйти' }).click()
  await expect(page).toHaveURL(ui + '/login')
  const personal = page.waitForResponse(isPersonalResponse)
  await login(page, 'b')

  // Then
  await expectPersonalFlag(await personal, false)
  await expectLegacy(page, economics + query + '&ui=legacy' + hash)
  await expectCustomPeriod(page)
})

// allureid: 39088666-4f8a-4a4c-9641-682ff7180f51
test('отзыв общей сессии при возврате B ведёт через штатную форму входа на stock', async ({ baseURL, page }) => {
  // Given
  const ui = baseURL!
  await startSession(page, ui, 'b')
  const documents = observeDocuments(page)
  const reactUrl = ui + economics + query
  await page.route(legacy + economics + query + '&ui=legacy', async route => {
    await page.context().request.get(legacy + '/logout', { maxRedirects: 0 })
    await route.continue()
  })

  // When
  await page.goto(reactUrl + hash, { waitUntil: 'commit' })
  await expect(page).toHaveURL(url => url.origin === legacy && url.pathname === '/login')

  // Then
  expect(documents).toEqual([
    { url: reactUrl, status: 200 },
    { url: legacy + economics + query + '&ui=legacy', status: 303 },
  ])
  await login(page, 'a')
  await expect(page).toHaveURL(legacy + stock)
})

// allureid: 1d855832-7e61-4316-bdd7-e547aed635dd
test('фото ЯМ в таблице и карточке обрабатываются как в Ozon', async ({ browser, page, baseURL }) => {
  // Given
  const ui = baseURL!
  await assignA(browser, ui)
  await startSession(page, ui, 'a')
  const good = '/static/photo-ok.svg'
  await page.route(good, route => route.fulfill({
    contentType: 'image/svg+xml', body: '<svg xmlns="http://www.w3.org/2000/svg" width="30" height="30"><circle r="20"/></svg>',
  }))
  await page.route('/static/photo-missing.svg', route => route.fulfill({ status: 404 }))
  for (const src of [good, '/static/photo-missing.svg', null]) {
    // When
    await page.route(legacy + catalogApi, async route => {
      const response = await route.fetch()
      expect(response.ok()).toBe(true)
      const data = await response.json()
      data.products[0].image_url = src
      await route.fulfill({ json: data })
    })
    await page.goto(ui + economics)
    await expectReact(page, ui + economics)

    // Then
    for (const selector of ['.ue1c-product-thumb', '.ue1c-drawer-thumb']) {
      if (selector === '.ue1c-drawer-thumb') await page.getByRole('button', { name: item }).click()
      const thumb = page.locator(selector)
      await expect(thumb).toBeVisible()
      if (src === good) {
        await expect(thumb.locator('img')).toHaveAttribute('loading', 'lazy')
        await expect(thumb.locator('img')).toHaveJSProperty('naturalWidth', 30)
      } else {
        await expect(thumb.locator('[aria-label="Нет фотографии"]')).toHaveText('Т')
        await expect(thumb.locator('img')).toHaveCount(0)
      }
    }
    await page.unroute(legacy + catalogApi)
  }
})
