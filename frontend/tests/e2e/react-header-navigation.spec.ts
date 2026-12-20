import { expect, test } from '@playwright/test'
import type { Locator, Page } from '@playwright/test'
import { assignAnalyzer, assignToggle, flag, legacy, login, startSession, stock, yandexFlag } from './redirect-fixtures'

const arrivals = '/supply-schedule'
const total = '/stock/total'
const economics = '/sales/unit-economics-1c'
const stockMenu = {
  'Остатки': '/stock',
  'Остатки Тотал': '/stock/total',
  'Поставки': '/stock/supplies',
  'Поставки FBO': '/stock/inbound',
  'Движение и ЗЦ': '/stock/cost-report',
}

function link(page: Page, name: string) {
  return page.getByRole('link', { name, exact: true })
}

async function openMenu(page: Page, name: string) {
  const menu = page.getByRole('button', { name, exact: true })
  await menu.press('Enter')
  await expect(menu).toHaveAttribute('aria-expanded', 'true')
}

async function expectLink(target: Locator, path: string) {
  await expect(target).toHaveAttribute('href', legacy + path)
}

// allureid: 117b7102-65a9-461b-9dc7-6d07a6a3bb1b
test('логотип и складское меню открывают документы FastAPI', async ({ page, baseURL }) => {
  // Given
  const ui = baseURL!
  await startSession(page, legacy, 'a')
  await startSession(page, ui, 'a')

  // When
  await openMenu(page, 'Сток')

  // Then
  const brand = link(page, 'РАКЕТА — на главную')
  await expectLink(brand, '/')
  await expectLink(link(page, 'Расписание поставок'), arrivals)
  for (const [name, path] of Object.entries(stockMenu)) await expectLink(link(page, name), path)
  await link(page, 'Остатки Тотал').click()
  await expect(page).toHaveURL(legacy + total)
  await expect(page.locator('#stock-total-table')).toBeAttached()
  await page.goBack()
  const mainDocument = page.waitForRequest((request) => request.isNavigationRequest() && request.url() === legacy + '/')
  await brand.click()
  await mainDocument
  await expect(page).toHaveURL(legacy + stock)
})

// allureid: 6c27e7c5-6960-410f-b1be-ceeef99a0b18
test('история операций открывает первый кабинет из текущей React-сессии', async ({ page, baseURL }) => {
  // Given
  await startSession(page, legacy, 'a')
  await startSession(page, baseURL!, 'a')
  const store = 'qa-warehouse-2'
  const path = '/stock/' + store + '/operations'

  // When
  await openMenu(page, 'Сток')
  const history = link(page, 'История операций')
  await expectLink(history, path)
  await history.click()

  // Then
  await expect(page).toHaveURL(legacy + path)
  await expect(page.locator('a.back-link')).toHaveAttribute('href', '/stock/' + store)
})

// allureid: c284acda-8f90-41c5-b698-8d1c2b3c0f8b
test('профиль без кабинета ведёт на отказ в доступе FastAPI', async ({ page, baseURL }) => {
  // Given
  await startSession(page, legacy, 'b')
  await page.route('**/api/auth/session', async (route) => {
    const response = await route.fetch()
    if (!response.ok()) return route.fulfill({ response })
    const profile = await response.json() as { id: number; full_name: string }
    await route.fulfill({ json: { ...profile, first_store_slug: null } })
  })
  await startSession(page, baseURL!, 'b')
  await page.reload()

  // When
  await openMenu(page, 'Сток')
  const history = link(page, 'История операций')
  await expectLink(history, '/access-denied')
  await history.click()

  // Then
  await expect(page).toHaveURL(legacy + '/access-denied')
  await expect(page.getByRole('heading', { name: 'Нет доступных разделов' })).toBeVisible()
})

// allureid: 52b94500-482f-42a5-b7c9-f3d58be866e3
test('обычные пункты аналитики используют рабочие маршруты FastAPI', async ({ browser, page, baseURL }) => {
  // Given
  const ui = baseURL!
  await assignAnalyzer(browser, ui, [2])
  await startSession(page, legacy, 'a')
  await startSession(page, ui, 'a')
  const branches = { WB: '/analytics', ЯМ: '/analytics/yandex-market', Ozon: '/analytics/ozon' }
  const suffixes = { 'Анализатор': '/analyzer', 'Эфемериды': '/ephemerides', 'Продажи по API': '/sales-api' }

  // When
  await openMenu(page, 'Аналитика')

  // Then
  for (const [name, prefix] of Object.entries(branches)) {
    await openMenu(page, name)
    const group = page.getByRole('group', { name, exact: true })
    for (const [label, suffix] of Object.entries(suffixes)) {
      if (name === 'Ozon' && suffix === '/analyzer') continue
      await expectLink(group.getByRole('link', { name: label, exact: true }), prefix + suffix)
    }
  }
  await page.getByRole('group', { name: 'Ozon', exact: true }).getByRole('link', { name: 'Эфемериды' }).click()
  await expect(page).toHaveURL(legacy + '/analytics/ozon/ephemerides')
  await expect(page.locator('#ephemerides-config')).toBeAttached()
})

// allureid: cece7cc8-566c-4deb-9979-c46090992da2
test('флаг Ozon не переключает отчёты, вкладку WB и юнит-экономику ЯМ', async ({ browser, page, baseURL }) => {
  // Given
  const ui = baseURL!
  await assignAnalyzer(browser, ui, [2])
  await assignToggle(browser, ui, yandexFlag, [])
  await startSession(page, legacy, 'a')
  await startSession(page, ui, 'a')
  const reports = {
    'WB · Юниточная прибыль': '/reports/unit-profit',
    'WB · Целевая цена': '/reports/target-price',
    'WB · Расходы без ИУ': '/reports/standard-costs',
    'WB · Отчёт по СПП': '/reports/spp',
    'WB · Рейтинг товаров': '/reports/rating',
    'ЯМ · Юниточная прибыль': '/yandex-market/reports/unit-profit',
    'ЯМ · Целевая цена': '/yandex-market/reports/target-price',
    'ЯМ · Отчёт по СПП': '/yandex-market/reports/spp',
    'Ozon · Юниточная прибыль': '/ozon/reports/unit-profit',
    'Ozon · Целевая цена': '/ozon/reports/target-price',
  }

  // When
  await openMenu(page, 'Юнит-экономика 1С')
  await expectLink(link(page, 'Wildberries'), economics)
  await link(page, 'Яндекс Маркет').click()
  await expect(page).toHaveURL(legacy + economics + '/yandex-market?ui=legacy')
  await page.goBack()
  await expect(page).toHaveURL(ui + stock)
  await openMenu(page, 'Отчёты')

  // Then
  for (const [name, path] of Object.entries(reports)) await expectLink(link(page, name), economics + path)
  const [document] = await Promise.all([
    page.waitForResponse((response) => response.request().isNavigationRequest()
      && response.url() === legacy + economics + reports['Ozon · Юниточная прибыль']),
    link(page, 'Ozon · Юниточная прибыль').click(),
  ])
  expect(document.status()).toBe(200)
  await expect(page).toHaveURL(legacy + economics + reports['Ozon · Юниточная прибыль'])
  await expect(page.locator('main')).toContainText(/Юниточная прибыль/i)
})

// allureid: 94fc906e-22e9-4cf5-a67c-6aee195fae4b
test('расписание поддерживает клавиатуру, историю и новую вкладку', async ({ page, baseURL, context }) => {
  // Given
  const ui = baseURL!
  await startSession(page, legacy, 'a')
  await startSession(page, ui, 'a')
  const schedule = link(page, 'Расписание поставок')
  await page.locator('body').click({ position: { x: 1, y: 1 } })
  for (let count = 0; count < 20; count++) {
    if (await schedule.evaluate((element) => element === document.activeElement)) break
    await page.keyboard.press('Tab')
  }
  await expect(schedule).toBeFocused()

  // When
  await page.keyboard.press('Enter')

  // Then
  await expect(page).toHaveURL(legacy + arrivals)
  await expect(page.getByRole('heading', { name: 'Расписание поставок' })).toBeVisible()
  await page.goBack()
  await expect(page).toHaveURL(ui + stock)
  await page.goForward()
  await expect(page).toHaveURL(legacy + arrivals)
  await page.goBack()
  const [tab] = await Promise.all([context.waitForEvent('page'), schedule.click({ modifiers: ['ControlOrMeta'] })])
  await expect(tab).toHaveURL(legacy + arrivals)
  await expect(page).toHaveURL(ui + stock)
})

// allureid: ed0d7141-751c-4c8e-8a4e-8fcbd584a085
test('фичи остаются рабочим разделом React только для администратора', async ({ browser, page, baseURL }) => {
  // Given
  const ui = baseURL!
  const other = await browser.newPage()
  try {
    await startSession(page, ui, 'admin')
    await startSession(other, ui, 'b')

    // When
    await link(page, 'Фичи').click()

    // Then
    await expect(page).toHaveURL(ui + '/admin/feature-toggles')
    await expect(page.getByRole('heading', { name: 'Управление фичами' })).toBeVisible()
    await expect(page.locator('fieldset').filter({ hasText: flag }).or(
      page.getByRole('group', { name: /переключение.*Ozon/i }),
    ).first()).toBeVisible()
    await expect(link(other, 'Фичи')).toHaveCount(0)
  } finally {
    await other.close()
  }
})

// allureid: a5a6feb0-29fa-4e44-94a2-ae1f175ce716
test('выход завершает только React-сессию', async ({ page, baseURL }) => {
  // Given
  const ui = baseURL!
  await startSession(page, legacy, 'a')
  await startSession(page, ui, 'a')

  // When
  await page.getByRole('button', { name: 'Выйти', exact: true }).click()
  await expect(page).toHaveURL(ui + '/login')
  await page.goto(ui + stock)

  // Then
  await expect(page).toHaveURL(ui + '/login')
  await page.goto(legacy + stock)
  await expect(page).toHaveURL(legacy + stock)
})

// allureid: 397d03e3-3d51-4841-8af6-b264bc2cc11e
test('внешний финансовый отчёт открывается в новой вкладке', async ({ page, baseURL, context }) => {
  // Given
  const ui = baseURL!
  const finance = 'https://153.76.164.196/'
  await context.route(finance, (route) => route.fulfill({ contentType: 'text/html', body: '<title>Финансовый отчёт</title>' }))
  await startSession(page, ui, 'a')

  // When
  await openMenu(page, 'Финансовые отчёты')
  const [tab] = await Promise.all([context.waitForEvent('page'), link(page, 'Яндекс').click()])

  // Then
  await expect(tab).toHaveURL(finance)
  await expect(page).toHaveURL(ui + stock)
})

// allureid: 9718a2bb-e39b-47ec-9582-d465f40c3855
test('переход без сессии FastAPI ведёт на штатный вход', async ({ page, baseURL }) => {
  // Given
  await startSession(page, baseURL!, 'a')

  // When
  await link(page, 'Расписание поставок').click()

  // Then
  await expect(page).toHaveURL(legacy + '/login')
  await login(page, 'a')
  await expect(page).toHaveURL(legacy + stock)
})

// allureid: ba521325-5e4e-43cb-ae51-3bf75463690b
test('прямой React-адрес складской заглушки остаётся доступен', async ({ page, baseURL }) => {
  // Given
  const ui = baseURL!
  await startSession(page, legacy, 'a')
  await startSession(page, ui, 'a')

  // When
  await page.goto(ui + total)

  // Then
  await expect(page).toHaveURL(ui + total)
  await expect(page.getByText('Эта страница появится в будущем')).toBeVisible()
  await openMenu(page, 'Сток')
  await link(page, 'Остатки Тотал').click()
  await expect(page).toHaveURL(legacy + total)
  await expect(page.locator('#stock-total-table')).toBeAttached()
})
