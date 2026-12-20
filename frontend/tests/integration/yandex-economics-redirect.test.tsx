import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { Link, MemoryRouter, useLocation } from 'react-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import App from '../../src/App'
import { useSession } from '../../src/auth/session'

const page = '/sales/unit-economics-1c/yandex-market'
const query = '?period_days=14&date_from=2026-10-01&date_to=2026-10-03&tag=a%2Bb&tag=&tag=c'
const hash = '#details'
const target = page + query + hash
const legacy = 'https://legacy.example.test'
const legacyTarget = legacy + page + query + '&ui=legacy' + hash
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

function stubNetwork(session: () => Response | Promise<Response>, flags: () => Response | Promise<Response>) {
  const fetchMock = vi.fn(async (path: string) => {
    if (path === '/api/auth/session') return session()
    if (path === personalApi) return flags()
    throw new Error('Unexpected request ' + path)
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

function pendingResponse() {
  let resolve!: (response: Response) => void
  const response = new Promise<Response>((complete) => { resolve = complete })
  return { response, finish: (value: Response) => act(async () => resolve(value)) }
}

function expectWaiting() {
  expect(screen.getByLabelText('Текущий адрес').textContent).toBe(target)
  expect(screen.queryByRole('heading', heading)).toBeNull()
  expect(screen.queryByRole('table')).toBeNull()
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
it('показывает демонстрационную таблицу ЯМ после подтверждения сессии и включённого флага', async () => {
  // Given
  const session = pendingResponse()
  const flags = pendingResponse()
  const requests = stubNetwork(() => session.response, () => flags.response)

  // When
  open()

  // Then
  expectWaiting()
  expect(requests.mock.calls.map(([path]) => path)).toEqual(['/api/auth/session'])

  // When
  await session.finish(profile(2))
  await waitFor(() => expect(requests).toHaveBeenCalledWith(personalApi, expect.anything()))

  // Then
  expectWaiting()

  // When
  await flags.finish(flagResponse(true))

  // Then
  expect(await screen.findByRole('table')).toBeTruthy()
  expect(screen.getByRole('searchbox', { name: 'Поиск по всем столбцам таблицы' })).toBeTruthy()
  expect(screen.getByText('Итого · 3')).toBeTruthy()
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
