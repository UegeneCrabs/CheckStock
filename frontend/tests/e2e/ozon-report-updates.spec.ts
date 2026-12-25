import { expect, test } from '@playwright/test'
import { assignToggle, flag, legacy, startSession } from './redirect-fixtures'

const pagePath = '/sales/unit-economics-1c/ozon?period_days=14'
const reportApi = '/static/checkstock-ui/api/unit-economics-1c/ozon'
const latest = { version: 'V2', published_at: '2026-10-02T10:00:00Z' }
const initial = { version: 'V1', published_at: '2026-10-01T10:00:00Z' }
const product = {
  id: '16', name: 'Термокружка QA', store_slug: 'test-ozon', store_name: 'Тестовый Ozon', article: 'QA / 16',
  stock: { total: 3, fbs: 2, fbo: 1, fulfillment: 0, fulfillment_locations: [] },
  data_issues: [], period_issues: [], current_economics: {}, advertising: {}, tag_data: {},
}

// allureid: 12ecfc80-b7ba-4dc6-8797-c345dac7c43e
test('F28 · сверка версии и поток Ozon используют общую cookie и обновляют открытую таблицу', async ({ browser, page, context, baseURL }) => {
  // Given
  await assignToggle(browser, baseURL!, flag, [2])
  await startSession(page, legacy, 'a')
  const shared = (await context.cookies(legacy)).find(cookie => cookie.name === 'paketa_session')
  expect(shared).toBeTruthy()
  const publish = Promise.withResolvers<void>()
  const routeOrigin = { 'access-control-allow-origin': baseURL!, 'access-control-allow-credentials': 'true' }
  await page.route('**' + reportApi + '/catalog?*', route => route.fulfill({ json: { products: [product] } }))
  await page.route('**' + reportApi + '/metrics?*', async route => {
    const updated = await route.request().headerValue('x-ozon-report-version') === latest.version
    const { version, published_at } = updated ? latest : initial
    await route.fulfill({
      headers: {
        ...routeOrigin,
        'access-control-expose-headers': 'X-Ozon-Report-Version, X-Ozon-Report-Published-At',
        'X-Ozon-Report-Version': version,
        'X-Ozon-Report-Published-At': published_at,
      },
      json: { products: [{ ...product, economics_7d: { turnover: updated ? 20 : 10 } }] },
    })
  })
  await page.route('**' + reportApi + '/table-version?*', route => route.fulfill({ json: initial }))
  await page.route('**' + reportApi + '/table-events?*', async route => {
    await publish.promise
    await route.fulfill({
      headers: { ...routeOrigin, 'content-type': 'text/event-stream' },
      body: 'data: ' + JSON.stringify(latest) + '\n\n',
    })
  })
  const versionResponse = page.waitForResponse(response => new URL(response.url()).pathname === reportApi + '/table-version')
  const streamRequest = page.waitForRequest(request => new URL(request.url()).pathname === reportApi + '/table-events')
  const streamResponse = page.waitForResponse(response => new URL(response.url()).pathname === reportApi + '/table-events')
  const isDetail = (url: string) => new URL(url).pathname === reportApi && new URL(url).searchParams.has('article')

  // When
  await page.goto(baseURL + pagePath)
  const amount = page.locator('tbody td[data-value-column="4"]').first()
  const drawer = page.getByRole('dialog', { name: 'Карточка товара · ' + product.name })
  let refreshedDetail: ReturnType<typeof page.waitForRequest> | undefined
  try {
    await expect(amount).toHaveText('10')
    const version = await versionResponse
    expect(version.status()).toBe(200)
    expect(await version.json()).toEqual(initial)
    for (const request of [version.request(), await streamRequest]) {
      const url = new URL(request.url())
      expect(url.origin).toBe(legacy)
      expect(url.searchParams.get('period_days')).toBe('14')
      expect(url.searchParams.get('view')).toBe('metrics')
      expect(await request.headerValue('cookie')).toContain('paketa_session=' + shared!.value)
    }
    const detail = page.waitForResponse(response => isDetail(response.url()))
    await page.getByRole('button', { name: product.name, exact: true }).click()
    expect((await detail).status()).toBe(200)
    await expect(drawer).toBeVisible()
    refreshedDetail = page.waitForRequest(request => isDetail(request.url()))
  } finally {
    publish.resolve()
  }

  // Then
  expect(await (await streamResponse).headerValue('content-type')).toContain('text/event-stream')
  expect(await (await refreshedDetail)?.headerValue('x-ozon-report-version')).toBe(latest.version)
  await expect(amount).toHaveText('20')
  await expect(drawer).toBeVisible()
  await expect(page).toHaveURL(baseURL + pagePath)
})
