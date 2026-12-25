import { expect, test } from '@playwright/test'
import type { Locator, Page } from '@playwright/test'
import { legacy } from './redirect-fixtures'

const adminPath = '/admin/feature-toggles'
const adminApi = '/static/checkstock-ui/api/admin/feature-toggles'
const personalApi = '/static/checkstock-ui/api/ui/feature-toggles'
const adminHeading = 'Управление фичами'
const probeLabel = 'Тестовая фича alpha'
const password = 'feature-test-password'

const admin = { login: 'admin', name: 'Администратор' }
const a = { login: 'a', name: 'Пользователь A' }
const b = { login: 'b', name: 'Пользователь B' }

async function submitLogin(page: Page, account: typeof admin) {
  await page.getByLabel('Логин').fill(account.login)
  await page.getByLabel('Пароль').fill(password)
  await page.getByRole('button', { name: 'Войти', exact: true }).click()
  await expect(page.getByRole('link', { name: 'Открыть профиль пользователя' })).toHaveAttribute('title', account.name)
}

async function openWithLogin(page: Page, account: typeof admin, path = '/stock') {
  await page.goto(path)
  await submitLogin(page, account)
}

function alphaControls(page: Page) {
  const flag = page.getByRole('group', { name: 'Alpha', exact: true })
  return {
    checkboxA: flag.getByRole('checkbox', { name: 'Пользователь A (a)' }),
    save: flag.getByRole('button', { name: /сохранить/i }),
    saved: flag.getByText('Сохранено', { exact: true }),
  }
}

async function adminGet(page: Page) {
  return page.evaluate(async (path) => {
    const response = await fetch(path, { credentials: 'include' })
    const body = response.headers.get('Content-Type')?.includes('application/json')
      ? await response.json() as unknown
      : await response.text()
    return { status: response.status, body }
  }, legacy + adminApi)
}

async function adminPut(page: Page, enabledUserIds: number[]) {
  return page.evaluate(async ({ path, enabledUserIds }) => {
    const response = await fetch(path, {
      method: 'PUT',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ enabled_user_ids: enabledUserIds }),
    })
    const body = response.headers.get('Content-Type')?.includes('application/json')
      ? await response.json() as unknown
      : await response.text()
    return { status: response.status, body }
  }, { path: legacy + adminApi + '/alpha', enabledUserIds })
}

async function seedAssignments(page: Page, enabledUserIds: number[]) {
  const response = await adminPut(page, enabledUserIds)
  expect(response.status).toBe(200)
  expect(response.body).toEqual(expect.objectContaining({ key: 'alpha', enabled_user_ids: enabledUserIds }))
}

async function checkDisabledAfter(page: Page, action: () => Promise<unknown>) {
  const [response] = await Promise.all([
    page.waitForResponse((response) => new URL(response.url()).pathname === personalApi && response.ok()),
    action(),
  ])
  expect(await response.json()).toEqual({
    toggles: expect.arrayContaining([expect.objectContaining({ key: 'alpha', enabled: false })]),
  })
  await expect(page.getByLabel(probeLabel, { exact: true })).toHaveText('выключена')
}

async function tabTo(page: Page, target: Locator) {
  for (let tabs = 0; tabs < 40; tabs++) {
    if (await target.evaluate((element) => element === document.activeElement)) break
    await page.keyboard.press('Tab')
  }
  await expect(target).toBeFocused()
}

async function verifyKeyboardSave(page: Page, width: number, height: number) {
  // Given
  await page.setViewportSize({ width, height })
  await openWithLogin(page, admin)
  await seedAssignments(page, [])
  const menu = page.getByRole('button', { name: 'Меню', exact: true })
  if (await menu.isVisible()) await menu.click()
  await page.getByRole('link', { name: 'Фичи' }).click()
  await expect(page.getByRole('heading', { name: adminHeading })).toBeVisible()
  const { checkboxA, save, saved } = alphaControls(page)

  // When
  await tabTo(page, checkboxA)
  await page.keyboard.press('Space')
  await tabTo(page, save)
  await page.keyboard.press('Enter')

  // Then
  await expect(checkboxA).toBeChecked()
  await expect(saved).toBeVisible()
  const { scrollWidth, clientWidth } = await page.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth,
    clientWidth: document.documentElement.clientWidth,
  }))
  expect(scrollWidth).toBeLessThanOrEqual(clientWidth)
}

// Each test seeds its own assignment state on the real server before mutating it.
test.describe.configure({ mode: 'default' })

// allureid: 50436286-f781-4143-a4dc-41f0ae5791b0
test('назначение видно только выбранному пользователю на двух страницах до снятия', async ({ browser, baseURL, page }) => {
  // Given
  const [contextA, contextB] = await Promise.all([browser.newContext({ baseURL }), browser.newContext({ baseURL })])
  try {
    const [pageA, pageB] = await Promise.all([contextA.newPage(), contextB.newPage()])
    await openWithLogin(page, admin)
    await seedAssignments(page, [])
    await Promise.all([openWithLogin(pageA, a), openWithLogin(pageB, b)])
    await expect(pageA.getByLabel(probeLabel, { exact: true })).toHaveText('выключена')
    await expect(pageB.getByLabel(probeLabel, { exact: true })).toHaveText('выключена')
    await page.getByRole('link', { name: 'Фичи' }).click()
    const { checkboxA, save, saved } = alphaControls(page)

    // When
    await checkboxA.check()
    await save.click()
    await expect(saved).toBeVisible()
    await pageA.getByRole('link', { name: 'Тестовый переход к расписанию' }).click()

    // Then
    await expect(pageA).toHaveURL(/\/supply-schedule$/)
    await expect(pageA.getByLabel(probeLabel)).toHaveText('включена')
    await pageA.getByRole('link', { name: 'Тестовый переход к складу' }).click()
    await expect(pageA).toHaveURL(/\/stock$/)
    await expect(pageA.getByLabel(probeLabel)).toHaveText('включена')
    await Promise.all([pageA.reload(), checkDisabledAfter(pageB, () => pageB.reload())])
    await expect(pageA.getByLabel(probeLabel)).toHaveText('включена')
    await checkboxA.uncheck()
    await save.click()
    await expect(saved).toBeVisible()
    await checkDisabledAfter(pageA, () => pageA.reload())
  } finally {
    await Promise.all([contextA.close(), contextB.close()])
  }
})

// allureid: ef58b39c-07dd-477c-b7f2-a9c0b2a105cb
test('обычный пользователь не получает административные данные через страницу и API', async ({ browser, baseURL, page }) => {
  // Given
  const adminContext = await browser.newContext({ baseURL })
  try {
    const adminSession = await adminContext.newPage()
    await openWithLogin(adminSession, admin)
    await seedAssignments(adminSession, [2])
    const before = await adminGet(adminSession)
    expect(before.status).toBe(200)
    await openWithLogin(page, a, adminPath)

    // When
    const [read, write] = await Promise.all([adminGet(page), adminPut(page, [3])])

    // Then
    await expect(page.getByText('Нет доступа', { exact: true })).toBeVisible()
    await expect(page.getByRole('link', { name: 'Фичи' })).toHaveCount(0)
    await expect(page.getByRole('group', { name: 'Alpha' })).toHaveCount(0)
    for (const result of [read, write]) {
      expect(result.status).toBe(403)
      expect(result.body).toEqual(expect.objectContaining({ detail: expect.anything() }))
      expect(result.body).not.toHaveProperty('users')
      expect(result.body).not.toHaveProperty('toggles')
      expect(result.body).not.toHaveProperty('enabled_user_ids')
    }
    expect(await adminGet(adminSession)).toEqual(before)
  } finally {
    await adminContext.close()
  }
})

// allureid: 18f9b08f-61df-4d83-a192-d3d9789c6583
test('открывает страницу фич по прямому URL и загружает каталог после перезагрузки', async ({ page }) => {
  // Given
  const target = adminPath + '?source=test#toggles'
  const heading = page.getByRole('heading', { name: adminHeading })
  const waitForCatalog = () => page.waitForResponse((response) =>
    response.request().method() === 'GET' && new URL(response.url()).pathname === adminApi)
  await page.goto(target)
  await expect(page).toHaveURL(/\/login$/)

  // When
  const [openedCatalog] = await Promise.all([
    waitForCatalog(),
    submitLogin(page, admin).then(() => expect(heading).toBeVisible()),
  ])

  // Then
  await expect(page).toHaveURL(target)
  expect(openedCatalog.status()).toBe(200)

  // When
  const [reloadedCatalog] = await Promise.all([
    waitForCatalog(),
    page.reload(),
  ])

  // Then
  expect(reloadedCatalog.status()).toBe(200)
  await expect(page).toHaveURL(target)
  await expect(heading).toBeVisible()
  await expect(page.getByRole('group', { name: 'Alpha', exact: true })).toBeVisible()
})

// allureid: befb9501-38c6-416b-ad2e-1d63523783e3
test('сохраняет выбор клавиатурой на широком экране', async ({ page }) => {
  // Given / When / Then
  await verifyKeyboardSave(page, 1440, 900)
})

// allureid: 4cedd9b1-db32-41e9-85fe-a5ef0e5e99b2
test('сохраняет выбор клавиатурой на узком экране', async ({ page }) => {
  // Given / When / Then
  await verifyKeyboardSave(page, 390, 844)
})

// allureid: fb77ce73-e812-4201-88a5-f17907435193
test('выключает значение прежнего пользователя при смене аккаунта в той же вкладке', async ({ browser, baseURL, page }) => {
  // Given
  const adminContext = await browser.newContext({ baseURL })
  try {
    const adminSession = await adminContext.newPage()
    await openWithLogin(adminSession, admin)
    await seedAssignments(adminSession, [2])
  } finally {
    await adminContext.close()
  }
  await openWithLogin(page, a)
  const probe = page.getByLabel(probeLabel)
  await expect(probe).toHaveText('включена')

  // When
  await Promise.all([
    page.waitForRequest((request) => new URL(request.url()).pathname === '/api/auth/logout'),
    page.getByRole('button', { name: 'Выйти' }).click(),
  ])
  await expect(probe).toHaveText('выключена')
  await expect(page.getByRole('heading', { name: 'Вход в РАКЕТУ' })).toBeVisible()
  await expect(probe).toHaveText('выключена')

  // Then
  await checkDisabledAfter(page, () => submitLogin(page, b))
})
