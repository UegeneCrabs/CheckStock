import { expect, test } from '@playwright/test'
import type { Page } from '@playwright/test'
import { analyzerName } from '../fixtures/analyzer-route-data'
import { analyzer, assignAnalyzer, legacy, login, personalApi, startSession, stock } from './redirect-fixtures'

const uiLegacy = '?ui=legacy'
const query = '?tag=a&tag=b'
const hash = '#details'

async function openAnalyzer(page: Page) {
  await page.getByRole('button', { name: 'Аналитика', exact: true }).press('Enter')
  await page.getByRole('button', { name: 'Ozon', exact: true }).press('Enter')
  await page.getByRole('group', { name: 'Ozon', exact: true }).getByRole('link', { name: 'Анализатор' }).click()
}

async function expectReactAnalyzer(page: Page, target: string) {
  await expect(page).toHaveURL(target)
  await expect(page.getByRole('table', { name: /анализатор/i }).getByText(analyzerName, { exact: true })).toBeVisible()
}

async function expectLegacyAnalyzer(page: Page, target: string) {
  await expect(page).toHaveURL(legacy + target)
  await expect(page.locator('#analyzer-config')).toBeAttached()
}

// allureid: 7ebc122a-8fcc-4fb5-a205-ea3af1e9bd9b
test('назначенный пользователь открывает анализатор из меню и возвращается по истории', async ({ browser, baseURL, page }) => {
  // Given
  const ui = baseURL!
  await assignAnalyzer(browser, ui, [2])
  await startSession(page, legacy, 'a')
  await startSession(page, ui, 'a')

  // When
  await openAnalyzer(page)

  // Then
  await expectReactAnalyzer(page, ui + analyzer)
  await page.reload()
  await expectReactAnalyzer(page, ui + analyzer)
  await page.goBack()
  await expect(page).toHaveURL(ui + stock)
  await page.goForward()
  await expectReactAnalyzer(page, ui + analyzer)
})

// allureid: 6c450a5f-08d7-4c84-acf7-644278ba7119
test('из меню анализатора возвращается на FastAPI без лишней записи в истории', async ({ browser, baseURL, page }) => {
  // Given
  const ui = baseURL!
  await assignAnalyzer(browser, ui, [])
  await startSession(page, legacy, 'b')
  await startSession(page, ui, 'b')

  // When
  await openAnalyzer(page)

  // Then
  await expectLegacyAnalyzer(page, analyzer + uiLegacy)
  await page.goBack()
  await expect(page).toHaveURL(ui + stock)
  await openAnalyzer(page)
  await expectLegacyAnalyzer(page, analyzer + uiLegacy)
})

// allureid: 0255e004-3122-4068-96e6-de419422b41d
test('сохраняет прямой адрес FastAPI при переходе в React с общей сессией', async ({ browser, baseURL, page }) => {
  // Given
  const ui = baseURL!
  const target = analyzer + query + hash
  await assignAnalyzer(browser, ui, [2])
  await startSession(page, legacy, 'a')

  // When
  await page.goto(legacy + target)
  // Then
  await expectReactAnalyzer(page, ui + target)
  await page.reload()
  await expectReactAnalyzer(page, ui + target)
})

// allureid: 2a3e5ae1-c128-4c4c-abd7-88f0d9bd01d2
test('после смены аккаунта анализатор возвращается на FastAPI без цикла', async ({ browser, baseURL, page }) => {
  // Given
  const ui = baseURL!
  await assignAnalyzer(browser, ui, [2])
  await startSession(page, legacy, 'a')
  await startSession(page, ui, 'b')
  const documents: string[] = []
  page.on('request', (request) => {
    if (request.isNavigationRequest() && new URL(request.url()).pathname === analyzer) documents.push(request.url())
  })

  // When
  await page.goto(ui + analyzer + query + hash)

  // Then
  const target = analyzer + query + '&ui=legacy'
  await expectLegacyAnalyzer(page, target + hash)
  expect(documents).toEqual([ui + analyzer + query, legacy + target])
  await page.reload()
  await expectLegacyAnalyzer(page, target + hash)
})

// allureid: 7296f527-be2b-4a95-a714-d605a8ff9eb5
test('отзыв назначения действующего флага переключает анализатор обратно', async ({ browser, baseURL, page }) => {
  // Given
  const ui = baseURL!
  const other = await browser.newPage()
  try {
    await assignAnalyzer(browser, ui, [2])
    await startSession(page, legacy, 'a')
    await startSession(page, ui, 'a')
    await startSession(other, legacy, 'b')
    await page.goto(legacy + analyzer)
    await other.goto(legacy + analyzer)
    await expectReactAnalyzer(page, ui + analyzer)
    await expectLegacyAnalyzer(other, analyzer)

    // When
    await assignAnalyzer(browser, ui, [])
    await page.goto(legacy + analyzer)
    await other.goto(legacy + analyzer)

    // Then
    await expectLegacyAnalyzer(page, analyzer)
    await expectLegacyAnalyzer(other, analyzer)
  } finally {
    await other.close()
  }
})

// allureid: bec3ca18-e189-4247-a0c3-0573c61bcafd
test('из меню анализатора открывает FastAPI при сбое проверки флага React', async ({ browser, baseURL, page }) => {
  // Given
  const ui = baseURL!
  await assignAnalyzer(browser, ui, [2])
  await startSession(page, legacy, 'a')
  const [initialFlags] = await Promise.all([
    page.waitForResponse((response) => new URL(response.url()).pathname === personalApi && response.ok()),
    startSession(page, ui, 'a'),
  ])
  expect(await initialFlags.json()).toMatchObject({
    toggles: expect.arrayContaining([expect.objectContaining({ key: 'redirect_ozon_economics_to_react', enabled: true })]),
  })
  await page.route((url) => url.pathname === personalApi, (route) => route.fulfill({ status: 500 }))

  // When
  await openAnalyzer(page)

  // Then
  await expectLegacyAnalyzer(page, analyzer + uiLegacy)
})

// allureid: b9e1d5c6-f1cc-4602-a93b-85cda1d9a35b
test('отзыв общей сессии во время возврата ведёт на вход FastAPI и стартовую страницу', async ({ browser, baseURL, page }) => {
  // Given
  const ui = baseURL!
  await assignAnalyzer(browser, ui, [])
  await startSession(page, ui, 'b')
  await page.route(legacy + analyzer + '?tag=a&ui=legacy', async route => {
    await page.context().request.get(legacy + '/logout', { maxRedirects: 0 })
    await route.continue()
  })

  // When
  await page.goto(ui + analyzer + '?tag=a#details')
  await expect(page).toHaveURL(legacy + '/login#details')
  await expect(page.getByRole('heading', { name: 'Вход в РАКЕТУ' })).toBeVisible()
  await login(page, 'b')

  // Then
  await expect(page).toHaveURL(legacy + stock)
})
