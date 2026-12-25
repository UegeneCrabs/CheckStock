import { act, cleanup, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, useLocation } from 'react-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import App from '../../src/App'
import { useSession } from '../../src/auth/session'
import { analyzerData, analyzerName } from '../fixtures/analyzer-route-data'
import { requestPath } from '../fixtures/request-path'

const path = '/analytics/ozon/analyzer'
const legacy = 'https://legacy.example.test'
const personalApi = '/static/checkstock-ui/api/ui/feature-toggles'
const analyzerApi = '/static/checkstock-ui/api/analytics/ozon/analyzer'
const flag = 'redirect_ozon_economics_to_react'
const replace = vi.fn()

function CurrentPath() {
  const { pathname, search, hash } = useLocation()
  return <output aria-label="Текущий адрес">{pathname + search + hash}</output>
}

function open(target: string) {
  render(<MemoryRouter initialEntries={[target]}><App /><CurrentPath /></MemoryRouter>)
}

function pendingResponse() {
  let resolve!: (response: Response) => void
  const response = new Promise<Response>((complete) => { resolve = complete })
  return { response, finish: (value: Response) => act(async () => resolve(value)) }
}

function profile() {
  return Response.json({ id: 2, full_name: 'Пользователь A', first_store_slug: 'test-ozon' })
}

function flags(enabled: boolean) {
  return Response.json({ toggles: [{ key: flag, enabled }] })
}

function stubRequests(session: Response | Promise<Response>, toggles: Response | Promise<Response>) {
  const fetchMock = vi.fn(async (url: string, _options?: RequestInit) => {
    if (url === '/api/auth/session') return session
    if (url === personalApi) return toggles
    if (url === '/static/checkstock-ui/api/ui/context') return Response.json({ stores: [] })
    if (url.startsWith(analyzerApi + '?')) {
      const week = new URL(url, legacy).searchParams.get('week')
      return Response.json(analyzerData(week ?? '2026-12-14'))
    }
    throw new Error('Unexpected request ' + url)
  })
  vi.stubGlobal('fetch', (input: string, options?: RequestInit) => fetchMock(requestPath(input), options))
  return fetchMock
}

beforeEach(() => {
  useSession.setState(useSession.getInitialState(), true)
  replace.mockReset()
  vi.stubGlobal('location', { replace })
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
  vi.unstubAllEnvs()
  vi.unstubAllGlobals()
})

// allureid: 93f76553-d859-4dae-ab98-1c59489178d2
it('ожидает сессию и флаг перед загрузкой таблицы анализатора', async () => {
  // Given
  const session = pendingResponse()
  const personal = pendingResponse()
  const requests = stubRequests(session.response, personal.response)
  const target = path + '?trace=a&tag=b&tag=c#details'

  // When
  open(target)

  // Then
  expect(screen.getByText('Загружаем РАКЕТУ…')).toBeTruthy()
  expect(screen.queryByRole('table')).toBeNull()

  // When
  await session.finish(profile())
  await waitFor(() => expect(requests).toHaveBeenCalledWith(personalApi, expect.anything()))

  // Then
  expect(screen.getByRole('status', { name: /загружаем анализатор/i })).toBeTruthy()
  expect(screen.queryByRole('table')).toBeNull()
  expect(replace).not.toHaveBeenCalled()

  // When
  await personal.finish(flags(true))

  // Then
  expect(await screen.findByText(analyzerName, { exact: true })).toBeTruthy()
  expect(screen.getByLabelText('Текущий адрес').textContent).toBe(target)
  expect(replace).not.toHaveBeenCalled()
})

// allureid: 1c501a05-045e-406b-94fc-afc9f09cab2e
it('сохраняет повторные параметры и фрагмент при возврате на FastAPI', async () => {
  // Given
  stubRequests(profile(), flags(false))

  // When
  open(path + '?tag=a&tag=b&ui=preview#row-16')

  // Then
  await waitFor(() => expect(replace).toHaveBeenCalledExactlyOnceWith(
    legacy + path + '?tag=a&tag=b&ui=legacy#row-16',
  ))
  expect(screen.queryByRole('table')).toBeNull()
})

// allureid: b7328865-6486-4777-ad99-340fe77751cf
it('открывает FastAPI при ошибке чтения флагов', async () => {
  // Given
  stubRequests(profile(), new Response(null, { status: 500 }))

  // When
  open(path + '?tag=a#details')

  // Then
  await waitFor(() => expect(replace).toHaveBeenCalledExactlyOnceWith(
    legacy + path + '?tag=a&ui=legacy#details',
  ))
  expect(screen.queryByRole('table')).toBeNull()
})
