import { expect, test, type Locator, type Page } from '@playwright/test'

// allureid: c3aa8607-f575-489a-aa81-2606840d19d3
test('F05 · начальный индикатор виден немедленно, а профиль открывает маршрут до дедлайна', async ({ page }) => {
  // Given
  await page.emulateMedia({ reducedMotion: 'no-preference' })
  const release = Promise.withResolvers<void>()
  const requested = Promise.withResolvers<void>()
  await page.route('**/api/auth/session', async route => {
    requested.resolve()
    await release.promise
    await route.fulfill({ json: { id: 2, full_name: 'Тестовый Пользователь', first_store_slug: 'qa-store' } })
  })

  // When
  await page.goto('/stock/total')
  await requested.promise

  // Then
  try {
    const loading = page.getByRole('status').filter({ hasText: 'Загружаем РАКЕТУ…' })
    await expect(loading).toBeVisible({ timeout: 1_000 })
    expect(await loading.evaluate((status) =>
      [status, ...status.querySelectorAll('*')].some(element => {
        const style = getComputedStyle(element)
        return style.animationName !== 'none' && style.animationIterationCount === 'infinite'
      }),
    )).toBe(true)
    await expect(page.getByRole('banner')).toHaveCount(0)
    await expect(page.getByLabel('Логин')).toHaveCount(0)
    await expect(page.getByRole('button', { name: 'Повторить' })).toHaveCount(0)
  } finally {
    release.resolve()
  }
  await expect(page.getByRole('heading', { name: 'Остатки Тотал' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Открыть профиль пользователя' })).toHaveAttribute('title', 'Тестовый Пользователь')
  await expect(page.getByText('Загружаем РАКЕТУ…')).toHaveCount(0)
  await expect(page).toHaveURL(/\/stock\/total$/)
})

async function openOffline(page: Page) {
  let requests = 0
  await page.clock.install()
  await page.route('**/api/auth/session', async route => {
    requests++
    await route.fulfill({ status: 503, json: { detail: 'unavailable' } })
  })
  await page.goto('/stock')
  const status = page.getByRole('status').filter({ hasText: 'Загружаем РАКЕТУ…' })
  await expect(status).toBeVisible()
  const scene = page.getByRole('img', { name: 'Курьер ищет коробку на складе' })
  await expect(scene).toHaveCount(0)
  return {
    requests: () => requests, status, scene,
    pause: page.getByRole('checkbox', { name: 'Приостановить анимацию' }),
    retry: page.getByRole('button', { name: 'Повторить' }),
  }
}

function moving(element: Locator) {
  return element.evaluate(node => node.getAnimations({ subtree: true }).some(a => a.playState === 'running'))
}

// allureid: cf4de1bb-71dd-4ff7-a978-3e92d516c9bd
test('F17 · на 320 px без движения ошибка доступна с клавиатуры', async ({ page }) => {
  // Given
  await page.setViewportSize({ width: 320, height: 640 })
  await page.emulateMedia({ reducedMotion: 'reduce' })
  const { status, scene, pause, retry } = await openOffline(page)
  expect(await moving(status)).toBe(false)

  // When
  await page.clock.fastForward(30_000)

  // Then
  await expect(page.getByRole('alert')).toHaveText('Сайт не отвечает')
  await expect(scene).toBeInViewport({ ratio: 1 })
  expect(await moving(scene)).toBe(false)
  await expect(pause).toHaveCount(0)
  await expect(retry).toBeInViewport({ ratio: 1 })
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
  await page.keyboard.press('Tab')
  await expect(retry).toBeFocused()
  await page.keyboard.press('Enter')
  await expect(status).toBeVisible()
  await expect(scene).toHaveCount(0)
})

// allureid: 89cfd820-bcd7-44c8-bda9-3d17730fb8c5
test('F29 · пауза управляет сценой, повтор из паузы запускает новую проверку', async ({ page }) => {
  // Given
  await page.emulateMedia({ reducedMotion: 'no-preference' })
  const { requests, status, scene, pause, retry } = await openOffline(page)
  await page.clock.fastForward(30_000)
  await expect(page.getByRole('alert')).toHaveText('Сайт не отвечает')
  await expect(scene).toBeVisible()
  expect(await moving(scene)).toBe(true)
  const before = requests()

  // When
  await pause.check()
  expect(await moving(scene)).toBe(false)
  await pause.uncheck()
  expect(await moving(scene)).toBe(true)
  await pause.check()

  // Then
  await expect(page.getByRole('alert')).toBeVisible()
  expect(requests()).toBe(before)
  await retry.click()
  await expect(status).toBeVisible()
  await expect(scene).toHaveCount(0)
  await expect(pause).toHaveCount(0)
  await expect.poll(requests).toBe(before + 1)
})
