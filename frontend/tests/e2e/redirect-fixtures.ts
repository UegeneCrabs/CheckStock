import { expect } from '@playwright/test'
import type { Browser, Page } from '@playwright/test'

export const legacy = 'http://localhost:' + (process.env.CHECKSTOCK_TEST_BACKEND_PORT ?? 18089)
export const stock = '/stock'
export const flag = 'redirect_ozon_economics_to_react'
export const yandexFlag = 'redirect_yandex_economics_to_react'
export const analyzer = '/analytics/ozon/analyzer'
export const personalApi = '/static/checkstock-ui/api/ui/feature-toggles'
const adminApi = '/static/checkstock-ui/api/admin/feature-toggles'

export async function choosePeriod(page: Page, days: string) {
  await page.getByRole('combobox', { name: 'Период экономики' }).click()
  await page.getByRole('option', { name: `${days} дней` }).click()
}

export async function login(page: Page, account: 'admin' | 'a' | 'b') {
  await page.getByLabel('Логин').fill(account)
  await page.getByLabel('Пароль').fill('feature-test-password')
  await page.getByRole('button', { name: 'Войти', exact: true }).click()
}

export async function startSession(page: Page, origin: string, account: 'admin' | 'a' | 'b') {
  const active = await page.context().request.get(legacy + '/api/auth/session')
  if (active.ok()) {
    const profile = await active.json() as { id: number }
    if (profile.id === { admin: 1, a: 2, b: 3 }[account]) {
      await page.goto(origin + stock)
      return
    }
    await page.context().request.get(legacy + '/logout', { maxRedirects: 0 })
  }
  await page.goto(origin + '/login')
  await login(page, account)
  await expect(page).toHaveURL(origin + stock)
}

export async function saveAssignments(page: Page, key: string, ids: number[]) {
  const result = await page.evaluate(async ({ path, ids }) => {
    const response = await fetch(path, {
      method: 'PUT',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ enabled_user_ids: ids }),
    })
    return { status: response.status, body: await response.json() as unknown }
  }, { path: legacy + adminApi + '/' + key, ids })
  expect(result).toEqual({ status: 200, body: expect.objectContaining({ key, enabled_user_ids: ids }) })
}

export async function assignToggle(browser: Browser, origin: string, key: string, ids: number[]) {
  const page = await browser.newPage()
  try {
    await startSession(page, origin, 'admin')
    await saveAssignments(page, key, ids)
  } finally {
    await page.close()
  }
}

export function assignAnalyzer(browser: Browser, origin: string, ids: number[]) {
  return assignToggle(browser, origin, flag, ids)
}
