import { act, cleanup, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, useLocation } from 'react-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import App from '../../src/App'
import { useSession } from '../../src/auth/session'
import { requestPath } from '../fixtures/request-path'

vi.mock('../../src/ozon/OzonEconomics', () => ({
  default: () => <h1>Юнит-экономика Ozon</h1>,
}))

const page = '/sales/unit-economics-1c/ozon'
const query = '?store=test-ozon&period_days=14'
const hash = '#details'
const legacy = 'https://legacy.example.test'
const personalApi = '/static/checkstock-ui/api/ui/feature-toggles'
const flag = 'redirect_ozon_economics_to_react'
const replace = vi.fn()
const heading = { name: 'Юнит-экономика Ozon' }

function CurrentPath() {
  const { pathname, search, hash } = useLocation()
  return <output aria-label="Текущий адрес">{pathname + search + hash}</output>
}

function open(path: string) {
  render(<MemoryRouter initialEntries={[path]}><App /><CurrentPath /></MemoryRouter>)
}

function profile(id = 2) {
  return Response.json({ id, full_name: 'Пользователь', first_store_slug: null })
}

function flagResponse(enabled: boolean) {
  return Response.json({ toggles: [{ key: flag, enabled }] })
}

function stubRequests(session: () => Response | Promise<Response>, flags: () => Response | Promise<Response>) {
  const fetchMock = vi.fn(async (path: string, _options?: RequestInit) => {
    if (path === '/api/auth/session') return session()
    if (path === personalApi) return flags()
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

// allureid: fca52542-12b5-49cf-a3d7-572d0caf7d58
it('ждёт сессию и чтение флага перед показом Ozon', async () => {
  // Given
  const session = pendingResponse()
  const flags = pendingResponse()
  const requests = stubRequests(() => session.response, () => flags.response)
  const target = page + query

  // When
  open(target)

  // Then
  expect(screen.getByLabelText('Текущий адрес').textContent).toBe(target)
  expect(screen.queryByRole('heading', heading)).toBeNull()
  expect(replace).not.toHaveBeenCalled()

  // When
  await session.finish(profile())
  await waitFor(() => expect(requests).toHaveBeenCalledWith(personalApi, expect.anything()))

  // Then
  expect(screen.getByLabelText('Текущий адрес').textContent).toBe(target)
  expect(screen.queryByRole('heading', heading)).toBeNull()
  expect(screen.getByRole('table', { name: 'Товары Ozon' }).querySelector('tbody td .economics-skeleton')).toBeTruthy()
  expect(document.querySelector('.ui-route-skeleton')).toBeNull()
  expect(replace).not.toHaveBeenCalled()

  // When
  await flags.finish(flagResponse(true))

  // Then
  expect(await screen.findByRole('heading', heading)).toBeTruthy()
  expect(screen.getByLabelText('Текущий адрес').textContent).toBe(target)
  expect(replace).not.toHaveBeenCalled()
})

// allureid: ea7b94b2-ceeb-4ab5-a5e2-80a6db4d769d
it('переходит на FastAPI с исходными параметрами и фрагментом при выключенном флаге', async () => {
  // Given
  stubRequests(() => profile(3), () => flagResponse(false))

  // When
  open(page + query + hash)

  // Then
  await waitFor(() => expect(replace).toHaveBeenCalledExactlyOnceWith(legacy + page + query + '&ui=legacy' + hash))
  expect(screen.queryByRole('heading', heading)).toBeNull()
})

// allureid: 779bc0c3-1a2c-4c8f-9394-a5f26054f250
it('переходит на FastAPI при ошибке чтения флагов', async () => {
  // Given
  stubRequests(() => profile(), () => new Response(null, { status: 500 }))

  // When
  open(page + query + hash)

  // Then
  await waitFor(() => expect(replace).toHaveBeenCalledExactlyOnceWith(legacy + page + query + '&ui=legacy' + hash))
  expect(screen.queryByRole('heading', heading)).toBeNull()
})

// allureid: 8de285ca-45ec-4386-b40c-108614b327be
it('оставляет соседний отчёт Ozon в React при выключенном флаге', async () => {
  // Given
  stubRequests(() => profile(3), () => flagResponse(false))
  const report = page + '/reports/unit-profit'

  // When
  open(report)

  // Then
  expect(await screen.findByRole('heading', { name: 'Ozon · Юниточная прибыль' })).toBeTruthy()
  expect(screen.getByLabelText('Текущий адрес').textContent).toBe(report)
  expect(replace).not.toHaveBeenCalled()
})
