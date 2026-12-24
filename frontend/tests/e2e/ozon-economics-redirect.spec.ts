import { expect, test } from '@playwright/test'
import type { Page } from '@playwright/test'
import { legacy } from './redirect-fixtures'
const stock = '/stock'
const ozon = '/sales/unit-economics-1c/ozon'
const query = '?store=test-ozon&period_days=14'
const hash = '#details'
const adminPath = '/admin/feature-toggles'
const adminApi = '/static/checkstock-ui/api/admin/feature-toggles'
const key = 'redirect_ozon_economics_to_react'

async function login(page: Page, account: 'admin' | 'a' | 'b') {
  await page.getByLabel('Логин').fill(account)
  await page.getByLabel('Пароль').fill('feature-test-password')
  await page.getByRole('button', { name: 'Войти', exact: true }).click()
}

async function startSession(page: Page, origin: string, account: 'admin' | 'a' | 'b') {
  await page.goto(origin + '/login')
  await login(page, account)
  await expect(page).toHaveURL(origin + stock)
}

async function expectLegacyOzon(page: Page, target: string) {
  await expect(page).toHaveURL(legacy + target)
  await expect(page.locator('#ozon-profit-prices-template')).toBeAttached()
}

async function expectReactOzon(page: Page, target: string) {
  await expect(page).toHaveURL(target)
  await expect(page.getByRole('region', { name: 'Юнит-экономика Ozon', exact: true })).toBeVisible()
}

async function openOzonMenu(page: Page) {
  const menu = page.getByRole('button', { name: 'Юнит-экономика 1С', exact: true })
  await menu.press('Enter')
  await expect(menu).toHaveAttribute('aria-expanded', 'true')
  await page.getByRole('link', { name: 'Ozon', exact: true }).click()
}

async function assignments(page: Page, ids: number[]) {
  const status = await page.evaluate(async ({ path, ids }) => {
    const response = await fetch(path, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ enabled_user_ids: ids }),
    })
    return response.status
  }, { path: adminApi + '/' + key, ids })
  expect(status).toBe(200)
}

// allureid: a73320a7-e7b0-473b-9800-4a3384b018f9
test('переходит из меню FastAPI на React и остаётся после обновления', async ({ browser, baseURL, page }) => {
  // Given
  const ui = baseURL!
  const admin = await browser.newPage({ baseURL })
  try {
    await startSession(admin, ui, 'admin')
    await assignments(admin, [2])
    await startSession(page, ui, 'a')
    await startSession(page, legacy, 'a')
    await expect(page.locator('[data-page-loading]')).toHaveCount(0)

    // When
    await openOzonMenu(page)

    // Then
    await expectReactOzon(page, ui + ozon)
    await page.reload()
    await expectReactOzon(page, ui + ozon)
  } finally {
    await admin.close()
  }
})

// allureid: 43bf89a5-6fe9-48d8-8913-9069a36a3690
test('после входа в React восстанавливает адрес прямой ссылки FastAPI', async ({ browser, baseURL, page }) => {
  // Given
  const ui = baseURL!
  const admin = await browser.newPage({ baseURL })
  try {
    await startSession(admin, ui, 'admin')
    await assignments(admin, [2])
    await startSession(page, legacy, 'a')
    const target = ozon + query + hash

    // When
    await page.goto(legacy + target)
    await expect(page).toHaveURL(ui + '/login')
    await login(page, 'a')

    // Then
    await expectReactOzon(page, ui + target)
  } finally {
    await admin.close()
  }
})

// allureid: afcaea95-2f60-40d0-8619-9d3ad5e39eb7
test('шапка React открывает юнит-экономику Ozon по персональному флагу', async ({ browser, baseURL, page }) => {
  // Given
  const ui = baseURL!
  const admin = await browser.newPage({ baseURL })
  const unassigned = await browser.newPage({ baseURL })
  try {
    await startSession(admin, ui, 'admin')
    await assignments(admin, [2])
    for (const [tab, account] of [[page, 'a'], [unassigned, 'b']] as const) {
      await startSession(tab, legacy, account)
      await startSession(tab, ui, account)
      const documents: string[] = []
      tab.on('request', (request) => {
        if (request.isNavigationRequest() && new URL(request.url()).pathname === ozon) documents.push(request.url())
      })

      // When
      await openOzonMenu(tab)

      // Then
      const target = ozon + '?ui=legacy'
      const expectDestination = () => account === 'a'
        ? expectReactOzon(tab, ui + ozon)
        : expectLegacyOzon(tab, target)
      await expectDestination()
      expect(documents).toEqual(account === 'a' ? [] : [legacy + target])
      await tab.goBack()
      await expect(tab).toHaveURL(ui + stock)
      await tab.goForward()
      await expectDestination()
    }
  } finally {
    await admin.close()
    await unassigned.close()
  }
})

// allureid: 8ac2f378-b84c-4e8e-ae6f-6860b9900d62
test('возвращает на FastAPI одним переходом при разных сессиях', async ({ browser, baseURL, page }) => {
  // Given
  const ui = baseURL!
  const admin = await browser.newPage({ baseURL })
  try {
    await startSession(admin, ui, 'admin')
    await assignments(admin, [2])
    await startSession(page, legacy, 'a')
    await startSession(page, ui, 'b')
    const documents: string[] = []
    page.on('request', (request) => {
      if (request.isNavigationRequest() && new URL(request.url()).pathname === ozon) documents.push(request.url())
    })
    const target = ozon + query + '&ui=legacy' + hash

    // When
    await page.goto(ui + ozon + query + hash)

    // Then
    await expectLegacyOzon(page, target)
    expect(documents).toEqual([ui + ozon + query, legacy + ozon + query + '&ui=legacy'])
    await page.reload()
    await expectLegacyOzon(page, target)
  } finally {
    await admin.close()
  }
})

// allureid: 16bf84b6-7f5b-4c7e-97bc-05d2750e6060
test('после возврата без сессии FastAPI ведёт на штатную стартовую', async ({ baseURL, page }) => {
  // Given
  const ui = baseURL!
  await startSession(page, ui, 'b')

  // When
  await page.goto(ui + ozon)
  await expect(page).toHaveURL(legacy + '/login')
  await login(page, 'b')

  // Then
  await expect(page).toHaveURL(legacy + stock)
})

// allureid: 87bef12d-e885-4142-a459-986b7facdba4
test('администратор переключает только назначенного сотрудника и отзывает назначение', async ({ browser, baseURL, page }) => {
  // Given
  const ui = baseURL!
  const a = await browser.newPage({ baseURL })
  const b = await browser.newPage({ baseURL })
  try {
    await startSession(page, ui, 'admin')
    await assignments(page, [])
    await startSession(a, ui, 'a')
    await startSession(a, legacy, 'a')
    await startSession(b, ui, 'b')
    await startSession(b, legacy, 'b')
    await page.goto(ui + adminPath)
    const flag = page.getByRole('group', { name: 'Переключение юнит-экономики Ozon на React' })
    const employee = flag.getByRole('checkbox', { name: 'Пользователь A (a)' })
    const save = flag.getByRole('button', { name: /сохранить/i })

    // When
    await employee.check()
    await save.click()
    await expect(flag.getByText('Сохранено', { exact: true })).toBeVisible()
    await a.goto(legacy + ozon)
    await b.goto(legacy + ozon)

    // Then
    await expectReactOzon(a, ui + ozon)
    await expectLegacyOzon(b, ozon)

    // When
    await employee.uncheck()
    await save.click()
    await expect(flag.getByText('Сохранено', { exact: true })).toBeVisible()
    await a.reload()

    // Then
    await expectLegacyOzon(a, ozon + '?ui=legacy')
    await a.goto(legacy + ozon)
    await expectLegacyOzon(a, ozon)
  } finally {
    await a.close()
    await b.close()
  }
})
