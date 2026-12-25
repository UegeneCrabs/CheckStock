import { expect, test } from '@playwright/test'
import type { Locator, Page } from '@playwright/test'
import { assignAnalyzer, assignToggle, flag, legacy, login, saveAssignments, startSession, stock, yandexFlag } from './redirect-fixtures'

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
test('ракета сохраняет адрес, складское меню открывает документы FastAPI', async ({ page, baseURL }) => {
  // Given
  const ui = baseURL!
  await startSession(page, legacy, 'a')
  await startSession(page, ui, 'a')

  // When
  await openMenu(page, 'Сток')

  // Then
  await expectLink(link(page, 'Расписание поставок'), arrivals)
  for (const [name, path] of Object.entries(stockMenu)) await expectLink(link(page, name), path)
  await link(page, 'Остатки Тотал').click()
  await expect(page).toHaveURL(legacy + total)
  await expect(page.locator('#stock-total-table')).toBeAttached()
  await page.goBack()
  await button(page, 'Запустить ракету').click()
  await expect(page).toHaveURL(ui + stock)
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
    await expect(page.getByRole('banner')).toHaveCSS('background-color', 'rgb(255, 255, 255)')
    await expect(link(page, 'Фичи')).toHaveCSS('color', 'rgb(35, 50, 74)')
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
test('выход в React завершает общую сессию', async ({ page, baseURL }) => {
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
  await expect(page).toHaveURL(legacy + '/login')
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
test('переход после отзыва общей сессии ведёт на штатный вход FastAPI', async ({ page, baseURL }) => {
  // Given
  await startSession(page, baseURL!, 'a')
  await page.route(legacy + arrivals, async route => {
    await page.context().request.get(legacy + '/logout', { maxRedirects: 0 })
    await route.continue()
  })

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

const sections = ['Сток', 'Расписание поставок', 'Аналитика', 'Юнит-экономика 1С', 'Отчёты', 'Финансовые отчёты', 'API и интеграции']
const widths = [320, 390, 768, 800, 801, 1000, 1001, 1360, 1361, 1439, 1440, 1920]

function button(page: Page, name: string) {
  return page.getByRole('button', { name, exact: true })
}

async function resize(page: Page, size: { width: number; height: number }) {
  await page.setViewportSize(size)
  // Дождаться обработки resize и отрисовки нового режима перед вводом и замерами.
  await page.evaluate(() => new Promise<void>(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve()))))
}

async function rect(locator: Locator) {
  return locator.evaluate(element => element.getBoundingClientRect().toJSON() as DOMRect)
}

// allureid: 1f35c086-4027-4f06-94d7-52444ffcefb8
test('шапка фиксирована и не сдвигает рабочую область на границах режимов', async ({ page, baseURL }) => {
  // Given
  await startSession(page, baseURL!, 'admin')
  const header = page.getByRole('banner')
  await page.addStyleTag({ content: 'main { min-height: 200vh }' })
  for (const width of widths) {
    // When
    await resize(page, { width, height: 844 })
    await page.evaluate(() => window.scrollTo({ top: 0, behavior: 'instant' }))

    // Then
    await expect(header).toHaveCSS('height', '48px')
    expect(await rect(header)).toMatchObject({ top: 0, width, height: 48 })
    expect((await rect(page.getByRole('main'))).top).toBe(48)
    if (width <= 800) await openMenu(page, 'Меню')
    await openMenu(page, 'Сток')
    expect((await rect(page.getByRole('main'))).top).toBe(48)
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width)
    await page.keyboard.press('Escape')
    if (width <= 800) await page.keyboard.press('Escape')
    await page.evaluate(() => window.scrollTo({ top: 100, behavior: 'instant' }))
    expect((await rect(header)).top).toBe(0)
  }
})

// allureid: 513ca4c8-7567-4477-8365-2f8d5cf05e93
test('центр семи разделов не зависит от прав, имени и площадки', async ({ page, baseURL }) => {
  // Given
  await startSession(page, baseURL!, 'admin')
  const header = page.getByRole('banner')
  for (const id of [1, 2]) {
    for (const full_name of ['Анна Иванова', 'Александра Константиновна Волкова-Соколовская']) {
      await page.route('**/api/auth/session', route => route.fulfill({ json: { id, full_name, first_store_slug: null } }))
      for (const path of [stock, '/analytics/analyzer', '/analytics/ozon/ephemerides', '/analytics/yandex-market/analyzer']) {
        // When
        await page.goto(baseURL + path)
        await expect(link(page, 'Открыть профиль пользователя')).toHaveAttribute('title', full_name)
        for (const width of [924, 1439, 1440, 1920]) {
          await resize(page, { width, height: 900 })

          // Then
          if (path === stock) await expect(header).toHaveCSS('background-color', 'rgb(255, 255, 255)')
          const active = button(page, path === stock ? 'Сток' : 'Аналитика')
          const ink = await button(page, 'Отчёты').evaluate(element => getComputedStyle(element).color)
          await expect(active).toHaveCSS('color', ink)
          await expect(active).not.toHaveCSS('background-color', 'rgba(0, 0, 0, 0)')
          const first = await rect(button(page, 'Сток'))
          const last = await rect(button(page, 'API и интеграции'))
          expect(Math.abs(first.left + last.right - width)).toBeLessThanOrEqual(4)
          expect(last.right).toBeLessThanOrEqual((await rect(link(page, 'Админ-панель'))).left)
          expect((await rect(header.locator('div').first())).right).toBeLessThanOrEqual(first.left)
          await expect(link(page, 'Фичи')).toHaveCount(id === 1 ? 1 : 0)
          if (width >= 1439) {
            for (const label of sections) await expect(header.getByText(label, { exact: true })).toBeVisible()
          }
        }
      }
      await page.unroute('**/api/auth/session')
    }
  }
})

// allureid: 2c0753ee-0d05-4ac1-9c3c-8a5af223986c
test('только нажатие переключает ветки аналитики', async ({ page, baseURL }) => {
  // Given
  await startSession(page, baseURL!, 'a')
  for (const width of [1024, 1440]) {
    await resize(page, { width, height: 768 })
    await openMenu(page, 'Аналитика')

    // When
    await button(page, 'Ozon').hover()
    await expect(button(page, 'Ozon')).toHaveAttribute('aria-expanded', 'false')
    await button(page, 'Ozon').click()
    await link(page, 'Анализатор').hover()
    await button(page, 'WB').hover()

    // Then
    await expect(button(page, 'Ozon')).toHaveAttribute('aria-expanded', 'true')
    await button(page, 'WB').click()
    await expect(button(page, 'Ozon')).toHaveAttribute('aria-expanded', 'true')
    await expect(button(page, 'WB')).toHaveAttribute('aria-expanded', 'true')
    await button(page, 'WB').click()
    await expect(button(page, 'WB')).toHaveAttribute('aria-expanded', 'false')
    await button(page, 'Аналитика').click()
  }
})

// allureid: 2fecf62b-1b8d-4d03-b822-f62905cf1613
test('шесть одинаковых панелей вмещаются в окно, на телефоне списки встроены', async ({ page, baseURL }) => {
  // Given
  await startSession(page, baseURL!, 'a')
  for (const width of [1440, 1024, 844, 390]) {
    await resize(page, { width, height: width === 844 ? 390 : 844 })
    if (width <= 800) await openMenu(page, 'Меню')
    for (const name of sections.filter(name => name !== 'Расписание поставок')) {
      // When
      await openMenu(page, name)
      const trigger = button(page, name)
      const panel = page.locator('#' + await trigger.getAttribute('aria-controls'))

      // Then
      const box = await rect(panel)
      expect(box.left).toBeGreaterThanOrEqual(0)
      expect(box.right).toBeLessThanOrEqual(width)
      if (width > 800) {
        expect(box.width).toBe(280)
        expect(box.top).toBeGreaterThanOrEqual((await rect(trigger)).bottom)
        expect(box.bottom).toBeLessThanOrEqual(page.viewportSize()!.height)
        await expect(panel).toHaveCSS('border-radius', '10px')
        await expect(panel).toHaveCSS('padding', '6px')
        await expect(panel).toHaveCSS('background-color', 'rgb(255, 255, 255)')
      } else {
        await expect(panel).toHaveCSS('border-width', '0px')
      }
      const rows = panel.locator('a:visible, button:visible')
      expect(await rows.count()).toBeGreaterThan(0)
      for (const row of await rows.all()) {
        await expect(row).toHaveCSS('font-size', '14px')
        await expect(row).toHaveCSS('padding-left', '12px')
        expect((await rect(row)).height).toBeGreaterThanOrEqual(width <= 800 ? 44 : 36)
      }
      await rows.last().focus()
      await expect(rows.last()).toBeInViewport({ ratio: 1 })
      await trigger.press('Enter')
    }
  }
})

// allureid: 0b7ec143-2b2f-4b79-8fae-ce2d6a6c4282
test('сенсорное меню содержит навигацию и служебные действия до выхода', async ({ browser, baseURL }) => {
  // Given
  const page = await browser.newPage({ hasTouch: true })
  try {
    await startSession(page, baseURL!, 'admin')
    await page.goto(baseURL + '/analytics/yandex-market/analyzer')
    for (const width of [320, 390, 740, 768, 800]) {
      await resize(page, { width, height: 568 })
      await expect(page.getByRole('navigation')).toBeHidden()
      await expect(page.getByText('Яндекс Маркет', { exact: true }).first()).toBeVisible()

      // When
      for (const name of ['Меню', 'Аналитика', 'ЯМ']) await button(page, name).tap()

      // Then
      const panel = page.locator('#bar-panel')
      await expect(panel).toHaveCSS('background-color', 'rgb(255, 255, 255)')
      expect(await rect(panel)).toMatchObject({ right: width, width: Math.min(width, 360) })
      await expect(page.getByRole('banner')).toHaveCSS('background-color', 'rgb(255, 204, 0)')
      await expect(button(page, 'Аналитика')).toHaveCSS('box-shadow', 'none')
      const badge = page.getByRole('banner').locator('.marketplace-badge')
      await expect(badge).toHaveCSS('background-color', 'rgba(0, 0, 0, 0)')
      await expect(badge).toHaveCSS('border-top-color', 'rgb(33, 33, 33)')
      await expect(button(page, 'Аналитика')).toHaveCSS('background-color', 'rgba(0, 0, 0, 0.1)')
      await expect(link(page, 'Анализатор')).toBeVisible()
      await expect(link(page, 'Анализатор')).toHaveCSS('box-shadow', 'none')
      await expect(link(page, 'Фичи')).toBeVisible()
      for (const item of await page.getByRole('banner').locator('a:visible, button:visible').all()) {
        const { width, height } = await rect(item)
        expect(Math.min(width, height)).toBeGreaterThanOrEqual(44)
      }
      await button(page, 'Выйти').scrollIntoViewIfNeeded()
      await expect(button(page, 'Выйти')).toBeInViewport({ ratio: 1 })
      await button(page, 'Меню').tap()
      await expect(button(page, 'Выйти')).toBeHidden()
    }
  } finally {
    await page.close()
  }
})

// allureid: 3dfc6fa5-f4d3-45d3-82b1-9b7fc98d9c13
test('смена режима закрывает все уровни меню', async ({ page, baseURL }) => {
  // Given
  await startSession(page, baseURL!, 'a')
  for (const [width, next] of [[801, 800], [800, 801], [924, 1439], [1439, 924]]) {
    await resize(page, { width, height: 768 })
    if (width <= 800) await openMenu(page, 'Меню')
    await openMenu(page, 'Аналитика')
    await openMenu(page, 'Ozon')
    await link(page, 'Анализатор').focus()

    // When
    await resize(page, { width: next, height: 768 })

    // Then
    await expect(page.getByRole('banner').locator('[aria-expanded=true]')).toHaveCount(0)
    await expect(page.locator(':focus:not(:visible)')).toHaveCount(0)
    await expect(button(page, 'Выйти')).toHaveCount(next <= 800 ? 0 : 1)
  }
})

// allureid: 672cc6e9-f1eb-46fb-a627-effe9adc822a
test('ожидание выхода сохраняется при смене режима', async ({ page, baseURL }) => {
  // Given
  await startSession(page, baseURL!, 'a')
  let requests = 0
  const gate = Promise.withResolvers<void>()
  await page.route('**/api/auth/logout', async route => {
    requests++
    await gate.promise
    await route.fulfill({ status: 204 })
  })
  await resize(page, { width: 390, height: 844 })

  // When
  await openMenu(page, 'Меню')
  const logout = button(page, 'Выйти')
  await logout.click()
  if (!await logout.isVisible()) await openMenu(page, 'Меню')
  await expect(logout).toBeDisabled()
  await resize(page, { width: 1440, height: 900 })

  // Then
  await expect(logout).toBeDisabled()
  gate.resolve()
  await expect(page).toHaveURL(baseURL + '/login')
  expect(requests).toBe(1)
})

// allureid: 265bff10-3815-42fc-ab38-66bcc3d46be0
test('после ошибки выхода можно повторить запрос', async ({ page, baseURL }) => {
  // Given
  await resize(page, { width: 1440, height: 900 })
  await startSession(page, baseURL!, 'a')
  let requests = 0
  await page.route('**/api/auth/logout', route => route.fulfill({ status: ++requests === 1 ? 500 : 204 }))

  // When
  await button(page, 'Выйти').click()

  // Then
  await expect(page.getByRole('alert')).toHaveText('Не удалось выйти. Попробуйте ещё раз.')
  await button(page, 'Выйти').click()
  await expect(page).toHaveURL(baseURL + '/login')
  expect(requests).toBe(2)
})

// allureid: 2d4b0b14-75f6-4ade-ab1b-94a129c19ed5
test('переход на FastAPI сохраняет размеры прежней шапки', async ({ page, baseURL }) => {
  // Given
  await startSession(page, legacy, 'a')
  await startSession(page, baseURL!, 'a')
  for (const width of [1000, 1440]) {
    await resize(page, { width, height: 900 })

    // When
    await openMenu(page, 'Сток')
    await link(page, 'Остатки Тотал').click()

    // Then
    await expect(page).toHaveURL(legacy + total)
    await expect(page.locator('#app-header')).toHaveCSS('height', width === 1000 ? '108px' : '64px')
    await page.goBack()
    await expect(page.locator('#app-header')).toHaveCSS('height', '48px')
  }
})

for (const item of [
  // allureid: 1811231c-ef7e-4763-acd8-43fc7f63e631
  { key: flag, path: '/ozon', product: 'Термокружка QA', sizes: [879, 800, 801, 1000, 1001, 1440] },
  // allureid: ad4c1715-f80f-4691-9847-3b9a25f88d91
  { key: yandexFlag, path: '/yandex-market', product: 'Тестовый товар ЯМ', sizes: [800, 801, 1440] },
]) {
  test('таблица и карточка под шапкой ' + item.path, async ({ browser, page, baseURL }) => {
    // Given
    await assignToggle(browser, baseURL!, item.key, [2])
    await startSession(page, baseURL!, 'a')
    await page.goto(baseURL + economics + item.path)
    const ozon = item.key === flag
    if (ozon) await page.getByRole('combobox', { name: 'Фильтр товаров' }).selectOption('all')
    for (const width of item.sizes) {
      await resize(page, { width, height: width === 879 ? 1176 : 900 })

      if (ozon) {
        const header = page.getByRole('banner')
        const bounds = await rect(header)
        expect(bounds.height, String(width)).toBe(48)
        const groups = await header.locator('.bar-brand:visible, .bar-nav:visible, .bar-tools:visible').all()
        expect(groups).toHaveLength(width <= 800 ? 2 : 3)
        for (const group of groups) {
          const box = await rect(group)
          expect(Math.abs(box.y + box.height / 2 - bounds.y - bounds.height / 2), String(width)).toBeLessThanOrEqual(1)
        }
        if (width <= 800) {
          await openMenu(page, 'Меню')
          await page.keyboard.press('Escape')
          await expect(button(page, 'Меню')).toBeFocused()
        }
      }

      // When
      await button(page, item.product).click()

      // Then
      const drawer = page.locator('.ue1c-drawer')
      await expect(drawer).toBeVisible()
      if (width <= 1050) {
        const toolbar = await rect(page.locator('.economics-toolbar'))
        await expect.poll(async () => (await rect(drawer)).top).toBeGreaterThanOrEqual(toolbar.bottom)
      } else {
        await expect.poll(async () => (await rect(drawer)).top).toBe(48)
      }
      await drawer.getByRole('button', { name: 'Закрыть', exact: true }).click()
      await expect(drawer).toBeHidden()
      expect((await rect(page.getByRole('main'))).top).toBe(48)
    }
    if (ozon) {
      await startSession(page, legacy, 'a')
      await resize(page, { width: 879, height: 1176 })
      await page.goto(legacy + economics + item.path + '?ui=legacy')
      await expect(page.locator('.ue1c-page.is-ozon-preview')).toBeVisible()
      await expect(page.locator('#app-header')).toHaveCSS('height', '60px')
    }
  })
}

// allureid: 3ec53d9b-5afc-4c7a-a6a6-3e4283bdc499
test('анализатор занимает высоту окна под шапкой', async ({ browser, page, baseURL }) => {
  // Given
  await assignAnalyzer(browser, baseURL!, [2])
  await startSession(page, baseURL!, 'a')
  await page.goto(baseURL + '/analytics/ozon/analyzer')
  await expect(page.getByRole('table', { name: /анализатор/i })).toBeVisible()
  for (const [width, height] of [[844, 390], [1440, 900]]) {
    await resize(page, { width, height })
    const main = page.getByRole('main')

    // When
    await openMenu(page, 'Аналитика')

    // Then
    expect(await rect(main)).toMatchObject({ top: 48, bottom: height })
    await page.keyboard.press('Escape')
    expect(await rect(main)).toMatchObject({ top: 48, bottom: height })
  }
})

// allureid: 4737b94f-7767-4c99-9ebd-6266617680d6
test('ракета взлетает при входе, обновлении страницы и нажатии', async ({ page, baseURL, context }) => {
  // Given
  const rocket = (tab: Page) => tab.locator('.brand-mark svg')
  const ui = baseURL!
  await page.emulateMedia({ reducedMotion: 'no-preference' })
  await startSession(page, ui, 'admin')

  // When
  const icon = rocket(page)
  await expect(icon).toBeVisible()
  await expect(icon).toHaveCSS('animation-iteration-count', '1')
  await expect(icon).not.toHaveCSS('animation-name', 'none')
  await icon.evaluate(async el => { await Promise.all(el.getAnimations().map(a => a.finished)) })

  // Then
  await expect(icon).toHaveCSS('transform', 'none')
  await page.setViewportSize({ width: 390, height: 800 })
  await expect(page.getByRole('button', { name: 'Меню', exact: true })).toBeVisible()
  await expect(icon).toHaveCSS('animation-name', 'none')
  await page.setViewportSize({ width: 1440, height: 900 })
  await link(page, 'Фичи').click()
  await expect(page).toHaveURL(ui + '/admin/feature-toggles')
  await expect(icon).toHaveCSS('animation-name', 'none')
  await page.addInitScript(() => {
    document.addEventListener('animationstart', event => {
      if (event.target instanceof SVGElement && event.target.closest('.brand-mark')) {
        const root = document.documentElement
        root.dataset.flights = String(Number(root.dataset.flights || 0) + 1)
      }
    })
  })
  await page.reload()
  await expect(page.locator('html')).toHaveAttribute('data-flights', '1')
  await icon.evaluate(async el => { await Promise.all(el.getAnimations().map(a => a.finished)) })
  const launch = button(page, 'Запустить ракету')
  await launch.click()
  await expect(page.locator('html')).toHaveAttribute('data-flights', '2')
  await launch.press('Enter')
  await expect(page.locator('html')).toHaveAttribute('data-flights', '3')
  await expect(page).toHaveURL(ui + '/admin/feature-toggles')
  await expect(page.locator('.brand-mark')).toHaveCSS('width', '30px')
  for (const [key, path] of [[flag, '/ozon'], [yandexFlag, '/yandex-market']] as const) {
    await saveAssignments(page, key, [1])
    const tab = await context.newPage()
    await tab.setViewportSize({ width: 1239, height: 900 })
    await tab.emulateMedia({ reducedMotion: 'no-preference' })
    await tab.addInitScript(() => {
      document.addEventListener('animationstart', event => {
        if (event.target instanceof SVGElement && event.target.closest('.brand-mark')) {
          event.target.getAnimations()[0]?.pause()
        }
      })
    })
    await tab.goto(ui + economics + path)
    const mark = tab.locator('.brand-mark')
    await expect(mark).toBeVisible()
    expect(await rect(mark)).toMatchObject({ width: 30, height: 30 })
    await expect(tab.getByRole('table').first()).toBeVisible()
    expect(await rect(mark)).toMatchObject({ width: 30, height: 30 })
    await expect(mark).toHaveCSS('overflow', 'visible')
    const flight = await rocket(tab).evaluate(el => {
      const animation = el.getAnimations()[0]
      const duration = Number(animation.effect!.getTiming().duration)
      const box = el.parentElement!.getBoundingClientRect()
      return Array.from({ length: 21 }, (_, i) => {
        animation.currentTime = duration * i / 20
        const rect = el.getBoundingClientRect()
        return {
          visible: Number(getComputedStyle(el).opacity) > 0.9,
          x: (rect.left + rect.right - box.left - box.right) / 2,
          y: (rect.top + rect.bottom - box.top - box.bottom) / 2,
        }
      })
    })
    expect(flight.at(-1)?.x).toBeCloseTo(0, 0)
    expect(flight.at(-1)?.y).toBeCloseTo(0, 0)
    const visible = flight.filter(frame => frame.visible)
    for (const { x, y } of visible) expect(x + y).toBeCloseTo(0, 0)
    const departure = visible.findIndex(frame => frame.x > 15 && frame.y < -15)
    expect(departure).toBeGreaterThan(0)
    expect(visible.slice(departure + 1).some(frame => frame.x < -15 && frame.y > 15)).toBe(true)
    await tab.close()
  }
  for (const reducedMotion of ['no-preference', 'reduce'] as const) {
    const tab = await context.newPage()
    await tab.emulateMedia({ reducedMotion })
    await tab.goto(ui + stock)
    await expect(rocket(tab)).toBeVisible()
    if (reducedMotion === 'reduce') await expect(rocket(tab)).toHaveCSS('animation-name', 'none')
    else await expect(rocket(tab)).not.toHaveCSS('animation-name', 'none')
    await tab.close()
  }
})

// allureid: 7fa7f11d-4052-4d60-9bc2-358e5fc58d59
test('полноэкранный режим страницы включается и выключается без перехода', async ({ browser, page, baseURL }) => {
  // Given
  const ui = baseURL!
  const url = ui + economics + '/yandex-market'
  await assignToggle(browser, ui, yandexFlag, [2])
  await startSession(page, ui, 'a')
  await resize(page, { width: 1239, height: 900 })
  await page.goto(url)
  const product = button(page, 'Тестовый товар ЯМ')
  await expect(product).toBeVisible()
  const enter = button(page, 'На весь экран')
  const leave = button(page, 'Выйти из полноэкранного режима')
  await expectLink(link(page, 'Интеграции и выгрузки'), '/admin/integrations')
  await expect(enter).toBeVisible()

  // When
  await enter.click()

  // Then
  await expect(leave).toBeVisible()
  expect(await page.evaluate(() => document.fullscreenElement === document.documentElement)).toBe(true)
  await leave.click()
  await expect(enter).toBeVisible()
  expect(await page.evaluate(() => document.fullscreenElement)).toBeNull()
  await enter.press('Enter')
  await expect(leave).toBeVisible()
  await page.evaluate(() => document.exitFullscreen())
  await expect(enter).toBeVisible()
  await expect(page).toHaveURL(url)
  await expect(product).toBeVisible()

  await resize(page, { width: 390, height: 800 })
  await openMenu(page, 'Меню')
  await enter.click()
  await expect(button(page, 'Меню')).toHaveAttribute('aria-expanded', 'false')
  await openMenu(page, 'Меню')
  await leave.click()
  await expect(button(page, 'Меню')).toHaveAttribute('aria-expanded', 'false')
  await openMenu(page, 'Меню')
  await page.evaluate(() => {
    document.documentElement.requestFullscreen = () => Promise.reject(new TypeError())
  })
  await enter.click()
  await expect(page.getByRole('alert')).toHaveText('Не удалось переключить полноэкранный режим')
  await expect(enter).toBeEnabled()
  await page.addInitScript(() => Object.defineProperty(document, 'fullscreenEnabled', { value: false }))
  await page.reload()
  await openMenu(page, 'Меню')
  await expect(link(page, 'Интеграции и выгрузки')).toBeVisible()
  await expect(enter).toHaveCount(0)
})
