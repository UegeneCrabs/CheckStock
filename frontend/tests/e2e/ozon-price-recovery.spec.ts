import { expect, test } from '@playwright/test'
import { readFileSync } from 'node:fs'
import { createServer } from 'node:http'
import { once } from 'node:events'

if (process.env.CHECKSTOCK_TEST_CHROME === '1') test.use({channel: 'chrome'})

const base = '/api/unit-economics-1c/ozon/prices'
const closed = 'Результат не подтверждён. Блокировка снята. Сверьте цену в Ozon перед новой отправкой'
const plan = {price: 1000.25, previous_price: 1000.25, min_price: 750, previous_min_price: 800, old_price: 1600, currency: 'RUB', impacts: []}

// allureid: 60b9168e-1ef7-4d98-af07-4da5bafdaee8
test('S16 · Обычная навигация обходит кеш предыдущего price-save.js', async ({page}) => {
  // Given
  const read = (path: string) => readFileSync(new URL('../../../' + path, import.meta.url), 'utf8')
  const layout = read('templates/layout/client-page.html')
  const templates = read('templates/economics/ozon/dashboard.html')
  const script = read('static/economics/ozon/price-save.js')
  const asset = '/static/economics/ozon/price-save.js'
  const previous = asset + '?v=20261211-minimum'
  const requests: string[] = []
  const now = new Date().toISOString()
  const x = {id: 'X', store: 'GOGOL', article: 'A-17', created_at: now, updated_at: now, state: 'closed_unconfirmed', plan}
  const server = createServer((request, response) => {
    const url = request.url!
    requests.push(url)
    if (url.startsWith(asset)) {
      response.writeHead(200, {'Content-Type': 'text/javascript', 'Cache-Control': 'max-age=3600'})
      response.end(url === previous ? 'window.outdated = true' : script)
    } else if (url.startsWith(base)) {
      response.writeHead(200, {'Content-Type': 'application/json'})
      response.end(JSON.stringify(url === base + '/preview'
        ? {...x, id: 'Y', state: 'prepared', plan: {...plan, price: 1100}}
        : {items: [x], price_change_in_progress: false}))
    } else if (url.startsWith('/static/common/client-page.js?')) {
      response.writeHead(200, {'Content-Type': 'text/javascript'})
      response.end('window.CheckStockPage = {start() {}}')
    } else if (url === '/' || url === '/old') {
      response.writeHead(200, {'Content-Type': 'text/html; charset=utf-8'})
      response.end(url === '/old' ? '<script src="' + previous + '"></script>' : layout.replace('$client_header', templates +
        '<div id="root"><button id="ue1c-save-price">Сохранить цену</button></div>'))
    } else {
      response.writeHead(204)
      response.end()
    }
  })
  server.listen(0, '127.0.0.1')
  await once(server, 'listening')
  try {
    const address = server.address()
    if (!address || typeof address === 'string') throw new Error('Нет локального порта')
    const origin = 'http://127.0.0.1:' + address.port
    await page.goto(origin + '/old')
    expect(await page.evaluate(() => 'outdated' in window)).toBe(true)
    requests.length = 0
    // When
    await page.goto(origin)
    expect(await page.evaluate(() => 'outdated' in window)).toBe(false)
    expect(requests.filter(path => path.startsWith(asset))).toHaveLength(1)
    await page.clock.install()
    await page.evaluate(() => {
      const root = document.querySelector('#root')!
      root.append(document.querySelector<HTMLTemplateElement>('#ozon-profit-prices-template')!.content.cloneNode(true))
      const ui = (window as unknown as {OzonPriceSaveUI: {render: (...args: unknown[]) => void; preview: (root: Element) => void}}).OzonPriceSaveUI
      Object.assign(window, {OzonPricesUI: {snapshot: () => ({productId: 17, target_field: 'base_price', values: {base_price: 1100}})}})
      ui.render(root, {id: 17, article: 'A-17', store_slug: 'GOGOL'}, {canEdit: true})
      root.querySelector('button')!.onclick = () => ui.preview(root)
    })
    await page.getByText('Журнал цен').click()
    await page.getByRole('button', {name: closed}).click()
    await expect(page.getByRole('dialog')).toContainText(closed)
    await page.getByRole('button', {name: 'Закрыть'}).click()
    await page.clock.fastForward(60000)
    await page.getByText('Сохранить цену').click()
    await page.getByRole('button', {name: 'Подтвердить и отправить'}).waitFor()
    await page.getByText('Отмена').click()
    // Then
    expect(requests.filter(path => path === base + '/preview')).toHaveLength(1)
    expect(requests.filter(path => /\/(confirm|check)\?/.test(path))).toEqual([])
  } finally {
    server.close()
    server.closeAllConnections()
  }
})

// allureid: fd57e113-f59d-4c35-8bcd-7ea0eea29fe8
test('R04 · Из истории можно вернуться к новому подтверждению только минимума', async ({page}) => {
  // Given
  const now = Date.now()
  const x = {id: 'X', state: 'prepared', plan, updated_at: new Date(now).toISOString(), expires_at: new Date(now + 180000).toISOString()}
  const y = {...x, id: 'Y'}
  const items = [x]
  const posts: {path: string; body: unknown}[] = []
  await page.route('**/tests/fixtures/main.tsx*', route => route.fulfill({
    contentType: 'text/javascript', body: 'import "/tests/fixtures/OzonPriceProbe.tsx"',
  }))
  await page.route('**/static/checkstock-ui/**', route => {
    const request = route.request()
    const path = request.url().split('/static/checkstock-ui')[1]
    if (request.method() === 'POST') posts.push({path, body: request.postDataJSON()})
    if (path.startsWith(base + '/limits?')) return route.fulfill({json: {price: 1000.25, min_price: 800, currency: 'RUB'}})
    if (path.startsWith(base + '?')) return route.fulfill({json: {items, price_change_in_progress: false}})
    if (path === base + '/preview') {
      items.unshift(y)
      return route.fulfill({json: y})
    }
    if (path === base + '/Y/confirm?store=GOGOL') {
      const verified = new Date(now + 1000).toISOString()
      const done = {...y, state: 'succeeded', minimum_verified_at: verified, price_sent_at: null, updated_at: verified}
      items[0] = done
      return route.fulfill({json: done})
    }
    return route.fulfill({json: {rows: []}})
  })
  await page.goto('/')
  await page.getByText('Журнал изменения цен').click()
  await page.getByText('История операций').click()
  await page.getByRole('button', {name: /Готово к подтверждению/}).click()
  const confirm = page.getByRole('button', {name: 'Подтвердить отправку в Ozon'})
  await expect(confirm).toHaveCount(0)
  // When
  await page.getByText('Журнал изменения цен').click()
  await page.getByText('Минимальная цена Ozon').click()
  await page.getByLabel('Новый минимум, ₽').fill('750')
  await page.getByText('Сохранить цену').click()
  await page.getByText('Проверить изменение цены').click()
  await expect(page.getByRole('dialog')).toContainText(/1\s*000,25.*800.*750/)
  expect(posts).toMatchObject([{path: base + '/preview', body: {minimum_only: true, new_min_price: '750', store: 'GOGOL', article: 'A-17'}}])
  await confirm.focus()
  await page.keyboard.press('Enter')
  // Then
  await expect(page.getByRole('dialog')).toContainText(/минимум подтверждён|подтверждён.*минимум/i)
  await expect(confirm).toHaveCount(0)
  expect(posts.slice(1)).toEqual([{path: base + '/Y/confirm?store=GOGOL', body: {confirmed: true}}])
})
