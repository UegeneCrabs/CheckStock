import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { StrictMode } from 'react'
import { Link, MemoryRouter, useLocation } from 'react-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import App from '../../src/App'
import { useSession } from '../../src/auth/session'
import { a, aName, b, bName, calculated, calculationPath, catalogPath, contextPath, network, products, stock,
  turnoverPath, turnovers } from '../fixtures/yandex-economics'
import { requestPath } from '../fixtures/request-path'

const page = '/sales/unit-economics-1c/yandex-market'
const query = '?period_days=14&date_from=2026-10-01&date_to=2026-10-03&tag=a%2Bb&tag=&tag=c'
const hash = '#details'
const target = page + query + hash
const legacy = 'https://legacy.example.test'
const legacyTarget = legacy + page + query + '&ui=legacy' + hash
const dataApi = '/static/checkstock-ui/api/v2' + page
const personalApi = '/static/checkstock-ui/api/ui/feature-toggles'
const flag = 'redirect_yandex_economics_to_react'
const heading = { name: 'Яндекс Маркет', exact: true }
const placeholder = 'Эта страница появится в будущем'
const replace = vi.fn()

function NavigationProbe() {
  const { pathname, search, hash } = useLocation()
  return (
    <>
      <output aria-label="Текущий адрес">{pathname + search + hash}</output>
      <Link to={target}>Открыть проверяемый адрес</Link>
    </>
  )
}

function open(path = target) {
  render(<MemoryRouter initialEntries={[path]}><App /><NavigationProbe /></MemoryRouter>)
}

function profile(id: number) {
  return Response.json({ id, full_name: `Пользователь ${id}`, first_store_slug: null })
}

function flagResponse(enabled: boolean, key = flag) {
  return Response.json({ toggles: [{ key, enabled }] })
}

function stubNetwork(session: () => Response | Promise<Response>, flags: () => Response | Promise<Response>, data?: (path: string) => Promise<Response>) {
  const fetchMock = vi.fn(async (path: string, _options?: RequestInit) => {
    if (path === '/api/auth/session') return session()
    if (path === personalApi) return flags()
    if (data && (path.startsWith(dataApi) || path === catalogPath || path.startsWith(turnoverPath) || path === contextPath))
      return data(path)
    if (path === contextPath) return Response.json({ stores: [] })
    throw new Error('Unexpected request ' + path)
  })
  vi.stubGlobal('fetch', (input: string, options?: RequestInit) => fetchMock(requestPath(input), options))
  return fetchMock
}

function pendingResponse() {
  let resolve!: (response: Response) => void
  const response = new Promise<Response>((complete) => { resolve = complete })
  return { response, finish: (value: Response) => act(async () => resolve(value)) }
}

function expectWaiting(authenticated = true) {
  expect(screen.getByLabelText('Текущий адрес').textContent).toBe(target)
  expect(screen.queryByRole('heading', heading)).toBeNull()
  const table = screen.queryByRole('table', { name: 'Товары Яндекс Маркета' })
  if (authenticated) {
    expect(table?.querySelector('tbody td .economics-skeleton')).toBeTruthy()
    expect(table?.querySelector('tbody button')).toBeNull()
    expect(document.querySelector('.ui-route-skeleton, .ue1c-load-state')).toBeNull()
  } else expect(table).toBeNull()
  expect(screen.queryByText(placeholder)).toBeNull()
  expect(replace).not.toHaveBeenCalled()
}

async function expectLegacy() {
  await waitFor(() => expect(replace).toHaveBeenCalledExactlyOnceWith(legacyTarget))
  expect(screen.queryByRole('heading', heading)).toBeNull()
}

beforeEach(() => {
  useSession.setState(useSession.getInitialState(), true)
  replace.mockReset()
  vi.stubGlobal('location', { replace, origin: 'https://ui.example.test' })
  vi.stubEnv('VITE_CHECKSTOCK_LEGACY_ORIGIN', legacy)
  vi.stubGlobal('matchMedia', (media: string) => ({
    media,
    matches: false,
    addEventListener: () => {},
    removeEventListener: () => {},
  }))
})

afterEach(() => {
  cleanup()
  useSession.setState(useSession.getInitialState(), true)
  vi.unstubAllEnvs()
  vi.unstubAllGlobals()
})

// allureid: fca777c8-a5f2-4fae-b700-959461028e12
it('показывает таблицу с шиммерами после сессии и запрашивает пять ресурсов после флага', async () => {
  // Given
  const session = pendingResponse()
  const flags = pendingResponse()
  const catalog = pendingResponse()
  const stock = pendingResponse()
  const calculations = pendingResponse()
  const turnover = pendingResponse()
  const context = pendingResponse()
  const data = new Map([
    [catalogPath, catalog.response], [dataApi + '/stock', stock.response],
    [calculationPath, calculations.response], [turnoverPath, turnover.response], [contextPath, context.response],
  ])
  const requests = stubNetwork(() => session.response, () => flags.response,
    path => data.get(path.split('?')[0])!)

  // When
  render(<StrictMode><MemoryRouter initialEntries={[target]}><App /><NavigationProbe /></MemoryRouter></StrictMode>)

  // Then
  expectWaiting(false)
  await waitFor(() => expect(requests.mock.calls.map(([path]) => path)).toEqual(['/api/auth/session']))

  // When
  await session.finish(profile(2))
  await waitFor(() => expect(requests).toHaveBeenCalledWith(personalApi, expect.anything()))

  // Then
  expectWaiting()

  // When
  await flags.finish(flagResponse(true))

  // Then
  await waitFor(() => expect(requests.mock.calls.map(([path]) => path.split('?')[0])
    .filter(path => data.has(path)).sort()).toEqual([...data.keys()].sort()))
  expectWaiting()
  expect(screen.queryByText('Итого · 1')).toBeNull()
  const item = { article: 'REAL-SKU', store_slug: 'alpha' }
  await catalog.finish(Response.json({ ok: true, products: [{ ...item, product_key: item.article, name: 'Фонарь' }] }))
  await stock.finish(Response.json({ ok: true, stock: [{ ...item, sellable: 0 }] }))
  expect(screen.queryByText('REAL-SKU')).toBeNull()
  const period = new URLSearchParams('date_from=2026-10-01&date_to=2026-10-03')
  await turnover.finish(turnovers([{ ...item, economics_7d: { turnover: 120 } }], period))
  expect(await screen.findByText('REAL-SKU')).toBeTruthy()
  expect(screen.getAllByText(/^120,00\s₽$/)).toHaveLength(2)
  expect(requests.mock.calls.some(([path]) => path === `${turnoverPath}?${period}&scope=unit_economics`)).toBe(true)
  await calculations.finish(calculated([item], period))
  await context.finish(Response.json({ stores: [] }))
  expect(screen.getByRole('searchbox', { name: 'Поиск по всем столбцам таблицы' })).toBeTruthy()
  expect(screen.getByText('Итого · 1')).toBeTruthy()
  expect(screen.getByRole('navigation', { name: 'Страницы' })).toBeTruthy()
  expect(screen.queryByText(placeholder)).toBeNull()
  expect(document.title).toBe('CheckStock — Юнит-экономика 1С — Яндекс Маркет')
  expect(screen.getByLabelText('Текущий адрес').textContent).toBe(target)
  expect(replace).not.toHaveBeenCalled()
})

// allureid: 322169f6-8647-4171-bff5-d61f6a3a8f2d
it('заменяет адрес на FastAPI с одним ui=legacy при выключенном флаге', async () => {
  // Given
  stubNetwork(() => profile(3), () => flagResponse(false))

  // When
  open(page + query + '&ui=react&ui=old' + hash)

  // Then
  await expectLegacy()
})

// allureid: 8953eed5-c7b6-4ee1-ae33-8b2fd457fb3c
it('возвращает на FastAPI при отсутствии ключа ЯМ в ответе', async () => {
  // Given
  stubNetwork(() => profile(3), () => flagResponse(true, 'redirect_ozon_economics_to_react'))

  // When
  open()

  // Then
  await expectLegacy()
})

// allureid: f9efe289-e8c6-47f7-b6ec-c1a956983062
it('возвращает на FastAPI при ошибке чтения флагов', async () => {
  // Given
  stubNetwork(() => profile(3), () => new Response(null, { status: 500 }))

  // When
  open()

  // Then
  await expectLegacy()
})

// allureid: b7e7f9d0-f794-4955-937c-c262056ff1e2
it('ждёт флаги текущего аккаунта при доставке позднего ответа предыдущего аккаунта', async () => {
  // Given
  let userId = 2
  const previous = pendingResponse()
  const current = pendingResponse()
  const requests = stubNetwork(() => profile(userId), () => userId === 2 ? previous.response : current.response)
  open('/stock')
  await waitFor(() => expect(requests).toHaveBeenCalledWith(personalApi, expect.anything()))

  // When
  userId = 3
  await act(async () => window.dispatchEvent(new Event('focus')))
  await waitFor(() => expect(screen.getByRole('link', { name: 'Открыть профиль пользователя' }).title)
    .toBe('Пользователь 3'))
  fireEvent.click(screen.getByRole('link', { name: 'Открыть проверяемый адрес' }))
  await previous.finish(flagResponse(true))

  // Then
  expectWaiting()

  // When
  await current.finish(flagResponse(false))

  // Then
  await expectLegacy()
})

// allureid: 83134514-fc79-4752-a428-c43d19bb38ab
it('оставляет соседний отчёт ЯМ в React при выключенном флаге', async () => {
  // Given
  const flags = pendingResponse()
  const requests = stubNetwork(() => profile(3), () => flags.response)
  const report = page + '/reports/unit-profit'

  // When
  open(report)
  await waitFor(() => expect(requests).toHaveBeenCalledWith(personalApi, expect.anything()))
  await flags.finish(flagResponse(false))

  // Then
  expect(await screen.findByRole('heading', { name: 'ЯМ · Юниточная прибыль' })).toBeTruthy()
  expect(screen.getByLabelText('Текущий адрес').textContent).toBe(report)
  expect(replace).not.toHaveBeenCalled()
})

// allureid: 34b8ce44-2c78-4dc4-aea6-9976c4749e05
it('после 401 перепроверяет сессию и возвращает исходный адрес после входа', async () => {
  // Given
  let expired = false
  let signedInAgain = false
  const requests = network((url, options) => {
    if (url.pathname === '/api/auth/login' && options?.method === 'POST') {
      signedInAgain = true
      return profile(2)
    }
    if (url.pathname === '/api/auth/session') {
      return expired && !signedInAgain ? Response.json({ detail: 'auth_required' }, { status: 401 }) : profile(2)
    }
    if (url.pathname === personalApi) return flagResponse(true)
    if (url.pathname === calculationPath && !signedInAgain) {
      expired = true
      return Response.json({ ok: false, error: 'Требуется вход' }, { status: 401 })
    }
  })

  // When
  open()
  await screen.findByRole('heading', { name: 'Вход в РАКЕТУ' })
  expect(screen.getByLabelText('Текущий адрес').textContent).toBe('/login')
  fireEvent.change(screen.getByLabelText('Логин'), { target: { value: 'account' } })
  fireEvent.change(screen.getByLabelText('Пароль'), { target: { value: 'password' } })
  fireEvent.click(screen.getByRole('button', { name: 'Войти' }))

  // Then
  expect(await screen.findByText(aName)).toBeTruthy()
  expect(screen.getByLabelText('Текущий адрес').textContent).toBe(target)
  expect(requests.mock.calls.filter(([path]) => path === '/api/auth/session').length).toBeGreaterThanOrEqual(2)
  expect(requests.mock.calls.filter(([path]) => path === '/api/auth/login')).toHaveLength(1)
})

// allureid: e79d8fe6-4b10-4704-bfb1-ff5f89a16ff6
it('изолирует каталог, расчёт и поздние ответы предыдущего аккаунта', async () => {
  // Given
  let userId = 2
  const stale = pendingResponse()
  const requests = network(url => {
    if (url.pathname === '/api/auth/session') return profile(userId)
    if (url.pathname === personalApi) return flagResponse(true)
    if (url.pathname === calculationPath) return userId === 2 ? stale.response : calculated([b], url.searchParams)
    if (userId === 3 && url.pathname === catalogPath) return Response.json({ ok: true, products: products.filter(row => row.store_slug === 't') })
    if (userId === 3 && url.pathname === turnoverPath) return turnovers([b], url.searchParams)
    if (userId === 3 && url.pathname === dataApi + '/stock') return Response.json({ ok: true, stock: stock.filter(row => row.store_slug === 't') })
  })
  open()
  await waitFor(() => expect(requests.mock.calls.some(([path]) => path.startsWith(calculationPath))).toBe(true))

  // When
  userId = 3
  await act(async () => window.dispatchEvent(new Event('focus')))
  expect(await screen.findByText(bName)).toBeTruthy()
  await stale.finish(calculated([a]))

  // Then
  expect(screen.getByText(bName)).toBeTruthy()
  expect(screen.queryByText(aName)).toBeNull()
  expect(screen.getByText('Итого · 1')).toBeTruthy()
  expect(requests.mock.calls.find(([path]) => path.startsWith(calculationPath))?.[1]?.signal?.aborted).toBe(true)
})
