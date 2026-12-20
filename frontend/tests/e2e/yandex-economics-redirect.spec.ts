import { expect, test } from '@playwright/test'
import type { Browser, Locator, Page, Response } from '@playwright/test'
import { assignToggle, legacy, login, personalApi, saveAssignments, startSession, stock, yandexFlag } from './redirect-fixtures'

const economics = '/sales/unit-economics-1c/yandex-market'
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
  await expect(page.getByRole('heading', { name, exact: true })).toBeVisible()
  await expect(page.getByText(placeholder, { exact: true })).toBeVisible()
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
test('меню FastAPI открывает React для A и Назад возвращает на FastAPI', async ({ browser, baseURL, page }) => {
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
  await page.reload()
  await expectReact(page, ui + target)
})

// allureid: 7baff9be-fd79-4f1a-974c-e1d3a4282c8e
test('меню React открывает заглушку ЯМ для A с одной React-сессией', async ({ browser, baseURL, page }) => {
  // Given
  const ui = baseURL!
  await assignA(browser, ui)
  await startSession(page, ui, 'a')

  // When
  await openEconomicsMenu(page)

  // Then
  await expectReact(page, ui + economics)
})

// allureid: 3e8e53fe-f692-486d-b858-e9fa84015656
test('меню React возвращает B в FastAPI с рабочей кнопкой Назад', async ({ browser, baseURL, page }) => {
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
})

// allureid: 820eaeea-e169-42bf-a9e3-4e6f7359bb78
test('возврат завершается при сессии A на FastAPI и B на React', async ({ browser, baseURL, page }) => {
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
test('после входа A в React восстанавливается адрес прямого перехода FastAPI', async ({ browser, baseURL, page }) => {
  // Given
  const ui = baseURL!
  await assignA(browser, ui)
  await startSession(page, legacy, 'a')
  const target = economics + query + hash

  // When
  await page.goto(legacy + target)
  await expect(page).toHaveURL(ui + '/login')
  await expect(page.getByText(placeholder, { exact: true })).toHaveCount(0)
  const personal = page.waitForResponse(isPersonalResponse)
  await login(page, 'a')

  // Then
  await expectPersonalFlag(await personal, true)
  await expectReact(page, ui + target)
})

// allureid: 1d7a15d5-3608-43f9-9279-5080455911ed
test('вход B в React после перехода из FastAPI возвращает A к шаблону', async ({ browser, baseURL, page }) => {
  // Given
  const ui = baseURL!
  await assignA(browser, ui)
  await startSession(page, legacy, 'a')

  // When
  await page.goto(legacy + economics + query + hash)
  await expect(page).toHaveURL(ui + '/login')
  const personal = page.waitForResponse(isPersonalResponse)
  await login(page, 'b')

  // Then
  await expectPersonalFlag(await personal, false)
  await expectLegacy(page, economics + query + '&ui=legacy' + hash)
  await expectCustomPeriod(page)
})

// allureid: 39088666-4f8a-4a4c-9641-682ff7180f51
test('возврат B без сессии FastAPI ведёт через штатную форму входа на stock', async ({ baseURL, page }) => {
  // Given
  const ui = baseURL!
  await startSession(page, ui, 'b')
  const documents = observeDocuments(page)
  const reactUrl = ui + economics + query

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
