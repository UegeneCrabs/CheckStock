import { expect, test } from '@playwright/test'
import type { BrowserContext, Page, Request } from '@playwright/test'
import { once } from 'node:events'
import { createServer } from 'node:http'
import { assignToggle, analyzer, flag, legacy, login, personalApi, startSession, stock, yandexFlag } from './redirect-fixtures'

const sessionApi = legacy + '/api/auth/session'
const jsonLogin = legacy + '/api/auth/login'
const jsonLogout = legacy + '/api/auth/logout'
const ozon = '/sales/unit-economics-1c/ozon'
const yandex = '/sales/unit-economics-1c/yandex-market'
const prefix = '/static/checkstock-ui'
const ozonApi = prefix + '/api/unit-economics-1c/ozon'
const commentApi = prefix + '/api/unit-economics-1c/product-comments/OZON'
const yandexApi = prefix + '/api/v2/marketplaces/yandex-market'
const analyzerApi = prefix + '/api/analytics/ozon/analyzer'
const fullName = 'Пользователь A'
const ozonProduct = 'Термокружка QA'
const yandexProduct = 'Тестовый товар ЯМ'
const avatar = (page: Page) => page.getByRole('link', { name: 'Открыть профиль пользователя' })
const loginForm = (page: Page) => page.getByRole('heading', { name: 'Вход в РАКЕТУ' })
const cookie = async (context: BrowserContext) => (await context.cookies(legacy)).find(item => item.name === 'paketa_session')

function isSession(request: Request) {
  return request.method() === 'GET' && request.url() === sessionApi
}

async function expectProfile(page: Page) {
  await expect(page).toHaveURL(legacy + '/profile')
  await expect(page.getByRole('heading', { name: fullName, exact: true })).toBeVisible()
}

// allureid: 89d95911-b419-4b2d-8f5b-a84e7893f9c6
test('F01 · действующая сессия FastAPI работает в React, после обновления и при возврате', async ({ page, context, baseURL }) => {
  // Given
  await startSession(page, legacy, 'a')
  const shared = await cookie(context)
  expect(shared).toMatchObject({ httpOnly: true, sameSite: 'Lax' })
  const checks: Request[] = []
  const writes: string[] = []
  page.on('request', request => { if (isSession(request)) checks.push(request) })
  page.on('response', async response => {
    if ((await response.headerValue('set-cookie'))?.startsWith('paketa_session=')) writes.push(response.url())
  })

  // When
  await page.goto(baseURL + stock)
  await expect(avatar(page)).toHaveAttribute('title', fullName)
  await page.reload()
  await expect(avatar(page)).toHaveAttribute('title', fullName)
  await avatar(page).click()

  // Then
  await expectProfile(page)
  expect(await cookie(context)).toEqual(shared)
  expect(checks).toHaveLength(2)
  for (const check of checks) expect(await check.headerValue('cookie')).toContain('paketa_session=' + shared!.value)
  expect(writes).toEqual([])
})

// allureid: b7dceb26-02fb-4069-8eaf-73397c872077
test('F02 · React сразу открывает форму после 401 и возвращает точный адрес после общего входа', async ({ page, context, baseURL }) => {
  // Given
  const target = '/stock/total?view=short#details'
  const response = page.waitForResponse(item => isSession(item.request()))
  const logins: Request[] = []
  page.on('request', request => { if (request.method() === 'POST' && request.url() === jsonLogin) logins.push(request) })

  // When
  await page.goto(baseURL + target)
  const rejected = await response
  expect(rejected.status()).toBe(401)
  expect(await rejected.json()).toEqual({ detail: 'auth_required' })
  await expect(loginForm(page)).toBeVisible({ timeout: 1_000 })
  const success = page.waitForResponse(item => item.url() === jsonLogin && item.request().method() === 'POST')
  await login(page, 'a')

  // Then
  expect((await success).status()).toBe(200)
  expect(await (await success).headerValue('set-cookie')).toMatch(/^paketa_session=/)
  expect(logins).toHaveLength(1)
  await expect(page).toHaveURL(baseURL + target)
  await expect(page.getByRole('heading', { name: 'Остатки Тотал' })).toBeVisible()
  await expect(avatar(page)).toHaveAttribute('title', fullName)
  const shared = await cookie(context)
  await avatar(page).click()
  await expectProfile(page)
  expect(await cookie(context)).toEqual(shared)
})

// allureid: c5495dac-ff67-493c-a43c-fa7d2a32de1b
test('F03 · персональные флаги выбирают версию, а ui=legacy сохраняет остальные параметры', async ({ browser, page, baseURL }) => {
  // Given
  const ui = baseURL!
  const other = await browser.newPage()
  try {
    await assignToggle(browser, ui, flag, [2])
    await assignToggle(browser, ui, yandexFlag, [2])
    await startSession(page, legacy, 'a')
    await startSession(other, legacy, 'b')
    const destinations = [
      [ozon, 'period_days=7', page.getByRole('table', { name: 'Товары Ozon' })],
      [yandex, 'period_days=7', page.getByRole('table', { name: 'Товары Яндекс Маркета' })],
      [analyzer, 'tag=qa', page.getByRole('table', { name: /анализатор/i })],
    ] as const

    // When / Then
    for (const [path, query, view] of destinations) {
      const target = path + '?' + query + '#rows'
      const legacyView = path + '?' + query + '&ui=legacy#rows'
      await page.goto(legacy + target)
      await expect(page).toHaveURL(ui + target)
      await expect(avatar(page)).toHaveAttribute('title', fullName)
      await expect(view).toBeVisible()
      await other.goto(legacy + target)
      await expect(other).toHaveURL(legacy + target)
      await other.goto(ui + target)
      await expect(other).toHaveURL(legacy + legacyView)
      await expect(loginForm(other)).toHaveCount(0)
      await page.goto(legacy + legacyView)
      await expect(page).toHaveURL(legacy + legacyView)
      await expect(loginForm(page)).toHaveCount(0)
    }

    // Then
    await page.goto(ui + stock)
    await page.getByRole('button', { name: 'Юнит-экономика 1С', exact: true }).press('Enter')
    await page.getByRole('link', { name: 'Ozon', exact: true }).click()
    await expect(page).toHaveURL(ui + ozon)
  } finally {
    await other.close()
  }
})

// allureid: 2782cfe4-9b46-40c4-ba8b-7fa0677872df
test('F04 · таблицы, анализатор и фичи читают и пишут через основной origin с общей cookie', async ({ browser, page, baseURL }, testInfo) => {
  // Given
  const ui = baseURL!
  await assignToggle(browser, ui, flag, [1, 2])
  await assignToggle(browser, ui, yandexFlag, [1])
  await assignToggle(browser, ui, 'alpha', [])
  await startSession(page, legacy, 'admin')
  const requests: Request[] = []
  const publicAssets: string[] = []
  page.on('request', request => {
    const path = new URL(request.url()).pathname
    if (path.startsWith(prefix + '/api/') || path.startsWith('/api/auth/')) requests.push(request)
  })
  page.on('response', response => {
    const url = new URL(response.url())
    if (response.ok() && url.origin === ui && /^\/static\/(common|economics|images)\//.test(url.pathname)) {
      publicAssets.push(url.pathname)
    }
  })
  const text = `Проверить поставку и запас ${testInfo.repeatEachIndex}-${testInfo.retry}`
  const productFilter = page.getByRole('combobox', { name: 'Фильтр товаров' })

  // When
  await page.goto(ui + ozon)
  await productFilter.selectOption('all')
  const product = page.getByRole('button', { name: ozonProduct, exact: true })
  await expect(product).toBeVisible()
  const publication = await page.evaluate(async url => {
    const response = await fetch(url, { credentials: 'include' })
    return {
      version: response.headers.get('x-ozon-report-version'),
      publishedAt: response.headers.get('x-ozon-report-published-at'),
    }
  }, legacy + ozonApi + '/metrics?period_days=7&stock=all')
  expect(publication.version).toBeTruthy()
  expect(publication.publishedAt).toBeTruthy()
  const detail = page.waitForResponse(response => new URL(response.url()).pathname === ozonApi
    && new URL(response.url()).searchParams.has('article'))
  await product.click()
  expect((await detail).status()).toBe(200)
  await page.keyboard.press('Escape')
  const comment = page.getByRole('textbox', { name: 'Комментарий к товару ' + ozonProduct })
  await comment.fill(text)
  const saved = page.waitForResponse(response => response.url() === legacy + commentApi && response.request().method() === 'PUT')
  await comment.press('Tab')
  expect((await saved).status()).toBe(200)
  await page.reload()
  await productFilter.selectOption('all')
  await expect(comment).toHaveValue(text)

  await page.goto(ui + yandex)
  await expect(page.getByRole('table', { name: 'Товары Яндекс Маркета' })).toBeVisible()
  await page.getByRole('button', { name: yandexProduct, exact: true }).click()
  await expect(page.getByRole('complementary', { name: yandexProduct })).toBeVisible()

  await page.goto(ui + analyzer)
  const table = page.getByRole('table', { name: /анализатор/i })
  const notes = table.getByRole('button', { name: /^(Добавить запись|Записи) .*Термокружка QA$/ })
  await notes.click()
  await page.getByRole('button', { name: 'Новая запись' }).click()
  await page.getByRole('textbox', { name: 'Текст заметки' }).fill(text)
  const note = page.waitForResponse(response => response.url() === legacy + analyzerApi + '/notes' && response.request().method() === 'POST')
  await page.getByRole('button', { name: 'Сохранить', exact: true }).click()
  expect((await note).ok()).toBe(true)
  await page.reload()
  await expect(notes).toContainText(text)

  await page.goto(ui + '/admin/feature-toggles')
  const alpha = page.getByRole('group', { name: 'Alpha', exact: true })
  const assignment = alpha.getByRole('checkbox', { name: 'Пользователь A (a)' })
  await assignment.check()
  await alpha.getByRole('button', { name: /сохранить/i }).click()
  await expect(alpha.getByText('Сохранено', { exact: true })).toBeVisible()
  await page.reload()
  await expect(assignment).toBeChecked()

  // Then
  const ordinary = await browser.newPage()
  try {
    await startSession(ordinary, legacy, 'a')
    await ordinary.goto(ui + stock)
    await expect(avatar(ordinary)).toHaveAttribute('title', fullName)
    const rejected = await ordinary.evaluate(async url => {
      const response = await fetch(url, {
        method: 'PUT',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ store_slug: 'unavailable-store', article: 'QA / 16', text: 'Чужое изменение' }),
      })
      return { status: response.status, body: await response.json() as unknown }
    }, legacy + commentApi)
    expect(rejected).toEqual({ status: 403, body: { detail: 'forbidden' } })
    expect(await page.evaluate(async url => {
      const response = await fetch(url, { credentials: 'include' })
      return await response.json() as unknown
    }, legacy + commentApi)).toMatchObject({
      comments: expect.arrayContaining([expect.objectContaining({ article: 'QA / 16', text })]),
    })
  } finally {
    await ordinary.close()
  }
  const seen = new Set(requests.filter(request => request.method() !== 'OPTIONS')
    .map(request => request.method() + ' ' + new URL(request.url()).pathname))
  for (const item of [
    'GET /api/auth/session', 'GET ' + personalApi, 'GET ' + prefix + '/api/ui/context',
    'GET ' + ozonApi + '/catalog', 'GET ' + ozonApi + '/metrics', 'GET ' + ozonApi,
    'PUT ' + commentApi, 'GET ' + yandexApi + '/products', 'GET ' + yandexApi + '/turnover',
    'GET ' + prefix + '/api/v2' + yandex + '/stock', 'GET ' + prefix + '/api/v2' + yandex + '/calculations',
    'GET ' + analyzerApi, 'POST ' + analyzerApi + '/notes', 'PUT ' + prefix + '/api/admin/feature-toggles/alpha',
  ]) expect(seen).toContain(item)
  for (const request of requests) {
    expect(new URL(request.url()).origin, request.url()).toBe(legacy)
    if (request.method() !== 'OPTIONS' && await request.response()) {
      expect(await request.headerValue('cookie'), request.url()).toContain('paketa_session=')
    }
  }
  expect(publicAssets).toContain('/static/common/table-filter.css')
  expect(publicAssets).toContain('/static/images/favicon.svg')
})

// allureid: 66df7909-6943-47c2-978e-38ab28896ace
test('F19 · фокус после выхода FastAPI отзывает доступ в открытой вкладке React', async ({ page, context, baseURL }) => {
  // Given
  const main = await context.newPage()
  await startSession(main, legacy, 'a')
  await page.goto(baseURL + stock)
  await expect(avatar(page)).toHaveAttribute('title', fullName)
  await main.bringToFront()

  // When
  await main.goto(legacy + '/logout')
  const checked = page.waitForResponse(response => isSession(response.request()) && response.status() === 401)
  await page.bringToFront()
  await page.evaluate(() => window.dispatchEvent(new Event('focus')))

  // Then
  expect(await (await checked).json()).toEqual({ detail: 'auth_required' })
  await expect(loginForm(page)).toBeVisible()
  await expect(avatar(page)).toHaveCount(0)
})

// allureid: 5d3aa0f5-4ade-40d8-9741-1748351a519e
test('F20 · защищённое чтение с отозванным токеном запускает проверку сессии по 401', async ({ browser, page, context, request, baseURL }) => {
  // Given
  await assignToggle(browser, baseURL!, flag, [2])
  await startSession(page, legacy, 'a')
  await page.goto(baseURL + analyzer)
  await expect(page.getByRole('table', { name: /анализатор/i })).toBeVisible()
  const shared = await cookie(context)
  expect(shared).toBeTruthy()

  // When
  const revoked = await request.get(legacy + '/logout', {
    headers: { Cookie: 'paketa_session=' + shared!.value }, maxRedirects: 0,
  })
  expect(revoked.status()).toBe(303)
  expect(await cookie(context)).toEqual(shared)
  const read = page.waitForResponse(response => new URL(response.url()).pathname === analyzerApi && response.status() === 401)
  const checked = page.waitForResponse(response => isSession(response.request()) && response.status() === 401)
  await page.getByRole('button', { name: 'Предыдущая неделя' }).click()

  // Then
  expect(new URL((await read).url()).origin).toBe(legacy)
  expect(await (await checked).json()).toEqual({ detail: 'auth_required' })
  await expect(loginForm(page)).toBeVisible()
  await expect(page.getByRole('table', { name: /анализатор/i })).toHaveCount(0)
})

// allureid: f390998e-6c12-4865-a05d-b8c28f8e494d
test('F22 · старая cookie React требует одного входа по общей схеме', async ({ page, context, request, baseURL }) => {
  // Given
  const me = await request.post(legacy + '/login', {
    form: { login: 'a', password: 'feature-test-password' }, maxRedirects: 0,
  })
  expect(me.status()).toBe(303)
  const token = me.headers()['set-cookie']?.match(/^paketa_session=([^;]+)/)?.[1]
  expect(token).toBeTruthy()
  await context.addCookies([{ name: 'paketa_ui_session', value: token!, url: baseURL!, httpOnly: true, sameSite: 'Lax' }])

  // When
  const checked = page.waitForResponse(response => isSession(response.request()))
  await page.goto(baseURL + stock)
  expect((await checked).status()).toBe(401)
  await expect(loginForm(page)).toBeVisible()
  await login(page, 'a')

  // Then
  await expect(avatar(page)).toHaveAttribute('title', fullName)
  const shared = await cookie(context)
  expect(shared?.value).toBeTruthy()
  expect(shared?.value).not.toBe(token)
  await page.reload()
  await expect(avatar(page)).toHaveAttribute('title', fullName)
  await avatar(page).click()
  await expectProfile(page)
  await page.goBack()
  await expect(avatar(page)).toHaveAttribute('title', fullName)
  expect(await cookie(context)).toEqual(shared)
})

// allureid: 9c4544fd-d70e-467a-baa6-4b0324a4d33b
test('F24 · JSON-выход в React закрывает защищённую страницу FastAPI', async ({ page, context, baseURL }) => {
  // Given
  await startSession(page, baseURL!, 'a')
  const main = await context.newPage()
  await main.goto(legacy + '/profile')
  await expectProfile(main)
  const exited = page.waitForResponse(response => response.url() === jsonLogout && response.request().method() === 'POST')

  // When
  await page.getByRole('button', { name: 'Выйти' }).click()

  // Then
  expect((await exited).status()).toBe(204)
  await expect(loginForm(page)).toBeVisible()
  expect(await cookie(context)).toBeUndefined()
  await main.reload()
  await expect(main).toHaveURL(legacy + '/login')
  await expect(loginForm(main)).toBeVisible()
})

// allureid: b15139bb-db43-4102-95c6-dc701bb551f9
test('F27 · браузер блокирует профиль из другого origin того же сайта', async ({ page, context, baseURL }) => {
  // Given
  const third = createServer((_, response) => {
    response.writeHead(200, { 'Content-Type': 'text/html' })
    response.end('<!doctype html><title>CORS fixture</title>')
  })
  third.listen(0, '127.0.0.1')
  await once(third, 'listening')
  const address = third.address()
  if (!address || typeof address === 'string') throw new Error('Нет локального порта')
  try {
    await startSession(page, legacy, 'a')
    const shared = await cookie(context)
    await page.goto(baseURL + stock)
    await expect(avatar(page)).toHaveAttribute('title', fullName)
    const otherOrigin = 'http://localhost:' + address.port
    const other = await context.newPage()
    await other.goto(otherOrigin)
    const cdp = await context.newCDPSession(other)
    await cdp.send('Network.enable')
    const outgoing = Promise.withResolvers<Record<string, string>>()
    cdp.on('Network.requestWillBeSentExtraInfo', ({ headers }) => {
      const received = Object.fromEntries(Object.entries(headers).map(([name, value]) => [name.toLowerCase(), String(value)]))
      if (received.origin === otherOrigin) outgoing.resolve(received)
    })

    // When
    const result = await other.evaluate(async url => {
      try {
        const response = await fetch(url, { credentials: 'include' })
        return { status: response.status, body: await response.text() }
      } catch (error) {
        return { blocked: error instanceof TypeError }
      }
    }, sessionApi)

    // Then
    expect(result).toEqual({ blocked: true })
    expect((await outgoing.promise).cookie).toContain('paketa_session=' + shared!.value)
    await page.reload()
    await expect(avatar(page)).toHaveAttribute('title', fullName)
    expect(await cookie(context)).toEqual(shared)
  } finally {
    third.close()
    third.closeAllConnections()
  }
})
