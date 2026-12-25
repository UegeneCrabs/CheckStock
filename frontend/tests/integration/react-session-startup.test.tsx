import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { StrictMode } from 'react'
import { Link, MemoryRouter, useLocation } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../../src/App'
import { useSession } from '../../src/auth/session'
import { a, aName, contextPath, network, page as yandexPage, stores, turnoverPath, turnovers } from '../fixtures/yandex-economics'

const stock = '/stock'
const total = '/stock/total'
const loading = 'Загружаем РАКЕТУ…'
const offline = 'Сайт не отвечает'
const profileA = { id: 2, full_name: 'Пользователь A', first_store_slug: 'qa-store' }
const profileB = { id: 3, full_name: 'Пользователь B', first_store_slug: 'qa-store' }
const profile = (data = profileA) => Response.json(data)
const unavailable = () => Response.json({ detail: 'unavailable' }, { status: 503 })
const anonymous = () => Response.json({ detail: 'auth_required' }, { status: 401 })
const avatar = () => screen.getByRole('link', { name: 'Открыть профиль пользователя' })
const retry = () => screen.getByRole('button', { name: 'Повторить' })
const login = () => screen.getByRole('heading', { name: 'Вход в РАКЕТУ' })
const pendingAnswers: ((response: Response) => void)[] = []

function Navigation() {
  const { pathname, search, hash } = useLocation()
  return <>
    <output aria-label="Адрес тестовой страницы">{pathname + search + hash}</output>
    <Link to={total + '?entry=latest#rows'}>Тестовый переход</Link>
  </>
}

function open(target: string | { pathname: string; state: unknown } = stock, strict = false) {
  const app = <MemoryRouter initialEntries={[target]}><App /><Navigation /></MemoryRouter>
  return render(strict ? <StrictMode>{app}</StrictMode> : app)
}

function transport(
  read: (signal: AbortSignal) => Response | Promise<Response>,
  signIn = () => profile(),
  signedOut = () => {},
) {
  const attempts: AbortSignal[] = []
  vi.stubGlobal('fetch', vi.fn(async (input: string, options?: RequestInit) => {
    const { pathname } = new URL(input, 'http://localhost:8000')
    if (pathname === '/api/auth/session') {
      const signal = options?.signal
      if (!signal) throw new Error('Проверка сессии должна принимать сигнал отмены')
      attempts.push(signal)
      return read(signal)
    }
    if (pathname === '/api/auth/login') return signIn()
    if (pathname === '/api/auth/logout') {
      signedOut()
      return new Response(null, { status: 204 })
    }
    if (pathname === '/static/checkstock-ui/api/ui/feature-toggles') return Response.json({ toggles: [] })
    throw new Error('Неожиданный запрос: ' + pathname)
  }))
  return attempts
}

function answerLater() {
  const pending = Promise.withResolvers<Response>()
  pendingAnswers.push(pending.resolve)
  return pending
}

async function advance(ms = 0) {
  await act(async () => { await vi.advanceTimersByTimeAsync(ms) })
}

function expectLoading() {
  expect(screen.getByText(loading)).toBeTruthy()
  expect(screen.queryByText(offline)).toBeNull()
  expect(screen.queryByRole('button', { name: 'Повторить' })).toBeNull()
  expect(screen.queryByLabelText('Логин')).toBeNull()
  expect(screen.queryByRole('banner')).toBeNull()
}

beforeEach(() => {
  useSession.setState(useSession.getInitialState(), true)
  vi.stubGlobal('matchMedia', (media: string) => ({
    media,
    matches: false,
    addEventListener: () => {},
    removeEventListener: () => {},
  }))
})

afterEach(async () => {
  cleanup()
  await act(async () => {
    for (const resolve of pendingAnswers.splice(0)) resolve(unavailable())
  })
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

describe('Начальная и фоновая проверка сессии', () => {
  beforeEach(() => vi.useFakeTimers())

  // allureid: fd7b8b5f-1d5a-4970-95b8-d9add9cc6114
  it('F06 · после сетевой ошибки загружает профиль при повторе до дедлайна', async () => {
    // Given
    const first = answerLater()
    const second = answerLater()
    const reads = vi.fn().mockReturnValueOnce(first.promise).mockReturnValue(second.promise)
    const attempts = transport(reads)

    // When
    open()
    await advance()
    await act(async () => { first.reject(new TypeError('Сеть недоступна')) })

    // Then
    expectLoading()
    expect(attempts).toHaveLength(1)
    await advance(5_000)
    expect(attempts).toHaveLength(2)
    expectLoading()
    await act(async () => { second.resolve(profile()) })
    expect(avatar().title).toBe(profileA.full_name)
    expect(screen.queryByText(loading)).toBeNull()
  })

  it.each([
    // allureid: d8774b7d-f9b3-40b8-9728-b17bae33a481
    { name: 'F07 · временный HTTP 503', first: unavailable, next: anonymous, hasProfile: false },
    // allureid: 95eb1d4a-61ea-42f1-ad50-336165d20b85
    { name: 'F08 · неправильный формат профиля', first: () => Response.json({ ...profileA, id: '2' }), next: profile, hasProfile: true },
    // allureid: 7e5ec41f-5773-4c6d-8f13-011b0aadee31
    { name: 'F09 · HTTP 401 без auth_required', first: () => Response.json({ detail: 'unexpected' }, { status: 401 }), next: anonymous, hasProfile: false },
  ])('$name оставляет загрузку до определённого ответа', async ({ first, next, hasProfile }) => {
    // Given
    const reads = vi.fn().mockImplementationOnce(first).mockImplementation(() => next())
    const attempts = transport(reads)

    // When
    open(hasProfile ? total : stock)
    await advance()

    // Then
    expect(attempts).toHaveLength(1)
    expectLoading()
    await advance(10_000)
    expect(attempts).toHaveLength(2)
    expect(screen.queryByText(loading)).toBeNull()
    if (hasProfile) {
      expect(screen.getByRole('heading', { name: 'Остатки Тотал' })).toBeTruthy()
      expect(avatar().title).toBe(profileA.full_name)
    } else expect(login()).toBeTruthy()
  })

  // allureid: 19fba65e-84ad-411d-ae3c-580d61eafe09
  it('F10 · быстрые ошибки не завершают загрузку раньше 30 секунд', async () => {
    // Given
    const attempts = transport(unavailable)
    open()
    await advance()

    // When
    await advance(29_999)

    // Then
    expectLoading()
    expect(attempts.length).toBeGreaterThan(1)
    await advance(1)
    expect(screen.getByRole('alert').textContent).toContain(offline)
    expect(retry()).toBeTruthy()
    const expired = attempts.length
    await advance(30_000)
    expect(attempts).toHaveLength(expired)
  })

  // allureid: abb8416f-7ed9-4eef-a25e-cc2f9007cdd3
  it('F11 · зависшие попытки идут последовательно и поздний профиль игнорируется', async () => {
    // Given
    const first = answerLater()
    const attempts = transport(() => first.promise)
    const activeBeforeRequest: number[] = []
    const realFetch = globalThis.fetch
    vi.stubGlobal('fetch', (input: string, options: RequestInit) => {
      if (String(input).endsWith('/api/auth/session')) {
        activeBeforeRequest.push(attempts.filter(signal => !signal.aborted).length)
      }
      return realFetch(input, options)
    })
    open()
    await advance()

    // When
    await advance(29_999)
    expectLoading()
    expect(attempts.length).toBeGreaterThan(1)
    const expired = attempts.length
    await advance(1)
    await act(async () => { first.resolve(profile()) })
    await advance(30_000)

    // Then
    expect(activeBeforeRequest).toEqual(Array<number>(expired).fill(0))
    expect(attempts).toHaveLength(expired)
    expect(attempts.every(signal => signal.aborted)).toBe(true)
    expect(screen.getByRole('alert').textContent).toContain(offline)
    expect(screen.queryByRole('banner')).toBeNull()
  })

  // allureid: 8ebc276b-86f5-47b9-89ef-5a300c087bca
  it('F12 · двойное действие запускает один новый цикл, который может восстановить профиль', async () => {
    // Given
    let recover = false
    const pending = answerLater()
    const attempts = transport(() => recover ? pending.promise : unavailable())
    open()
    await advance(30_000)
    const expired = attempts.length
    const button = retry()
    recover = true

    // When
    act(() => { button.click(); button.click() })
    await advance(1)

    // Then
    expectLoading()
    expect(attempts).toHaveLength(expired + 1)
    await act(async () => { pending.resolve(profile()) })
    expect(avatar().title).toBe(profileA.full_name)
  })

  // allureid: 667d4b6d-a749-48b8-8efb-91df021e51d0
  it('F13 · навигация во время ожидания сохраняет актуальный адрес и исходный дедлайн', async () => {
    // Given
    const attempts = transport(() => answerLater().promise)
    async function navigateNearDeadline() {
      const app = open(stock + '?entry=first#top')
      await advance(29_000)
      const count = attempts.length
      fireEvent.click(screen.getByRole('link', { name: 'Тестовый переход' }))
      await advance(999)
      expectLoading()
      expect(attempts).toHaveLength(count)
      expect(attempts.filter(signal => !signal.aborted)).toHaveLength(1)
      return app
    }

    // When
    const first = await navigateNearDeadline()
    await advance(1)

    // Then
    expect(screen.getByRole('alert').textContent).toBe(offline)
    first.unmount()
    useSession.setState(useSession.getInitialState(), true)
    await navigateNearDeadline()
    await act(async () => { pendingAnswers.at(-1)!(profile()) })
    expect(screen.getByRole('heading', { name: 'Остатки Тотал' })).toBeTruthy()
    expect(screen.getByLabelText('Адрес тестовой страницы').textContent).toBe(total + '?entry=latest#rows')
  })

  // allureid: 62f3480a-197c-4521-92b7-9a6864039f04
  it('F14 · Strict Mode оставляет одну действующую стартовую попытку', async () => {
    // Given
    const pending = answerLater()
    const attempts = transport(() => pending.promise)

    // When
    open(stock, true)
    await advance()

    // Then
    expectLoading()
    expect(attempts).toHaveLength(1)
    expect(attempts[0].aborted).toBe(false)
    await act(async () => { pending.resolve(profile()) })
    expect(avatar().title).toBe(profileA.full_name)
    await advance(30_001)
    expect(attempts).toHaveLength(1)
    expect(screen.getByRole('heading', { name: 'Остатки', exact: true })).toBeTruthy()
    expect(screen.queryByRole('alert')).toBeNull()
  })

  // allureid: 59824ae6-fdf8-4fbe-82a6-15ce72b916b5
  it('F15 · уход отменяет исходный GET и игнорирует его поздний результат', async () => {
    // Given
    const pending = answerLater()
    const attempts = transport(() => pending.promise)
    const initial = open()
    await advance()

    // When
    initial.unmount()
    render(<h1>Другая страница</h1>)
    await act(async () => { pending.resolve(profile()) })
    await advance(60_000)

    // Then
    expect(attempts).toHaveLength(1)
    expect(attempts[0].aborted).toBe(true)
    expect(screen.getByRole('heading', { name: 'Другая страница' })).toBeTruthy()
    expect(screen.queryByRole('banner')).toBeNull()
    expect(screen.queryByRole('alert')).toBeNull()
  })

  // allureid: 95d739cd-bcbb-43f7-af36-5245600c3fa1
  it('F16 · старый ответ A не меняет сессию B после выхода и входа', async () => {
    // Given
    let hold = false
    let current = profileA
    const pending = answerLater()
    const attempts = transport(() => hold ? pending.promise : profile(current), () => {
      current = profileB
      return profile(current)
    }, () => { hold = false })
    open()
    await advance()
    expect(avatar().title).toBe(profileA.full_name)

    // When
    hold = true
    fireEvent.focus(window)
    await advance()
    const old = attempts.at(-1)!
    fireEvent.click(screen.getByRole('button', { name: 'Выйти' }))
    await advance()
    fireEvent.change(screen.getByLabelText('Логин'), { target: { value: 'b' } })
    fireEvent.change(screen.getByLabelText('Пароль'), { target: { value: 'test-password' } })
    fireEvent.click(screen.getByRole('button', { name: 'Войти' }))
    await advance()
    expect(avatar().title).toBe(profileB.full_name)
    const reads = attempts.length
    await act(async () => { pending.resolve(profile(profileA)) })
    await advance(30_000)

    // Then
    expect(old.aborted).toBe(true)
    expect(attempts).toHaveLength(reads)
    expect(avatar().title).toBe(profileB.full_name)
    expect(screen.getByRole('heading', { name: 'Остатки', exact: true })).toBeTruthy()
  })

  // allureid: a3425577-1f04-4150-ae2d-748dd03f2e27
  it('F18 · навигация и фокус сохраняют оболочку при временной недоступности сессии', async () => {
    // Given
    const navigationCheck = answerLater()
    const focusCheck = answerLater()
    const reads = vi.fn().mockImplementationOnce(() => profile())
      .mockReturnValueOnce(navigationCheck.promise).mockReturnValue(focusCheck.promise)
    const attempts = transport(reads)
    open()
    await advance()
    expect(avatar().title).toBe(profileA.full_name)

    // When
    fireEvent.click(screen.getByRole('link', { name: 'Тестовый переход' }))
    await advance()
    expect(attempts).toHaveLength(2)
    await act(async () => { navigationCheck.reject(new TypeError('Сеть недоступна')) })
    expect(avatar().title).toBe(profileA.full_name)
    fireEvent.focus(window)
    await advance()
    expect(attempts).toHaveLength(3)
    await advance(29_999)

    // Then
    expect(attempts[2].aborted).toBe(true)
    expect(attempts).toHaveLength(3)
    expect(screen.getByRole('heading', { name: 'Остатки Тотал' })).toBeTruthy()
    expect(avatar().title).toBe(profileA.full_name)
    expect(screen.queryByRole('alert')).toBeNull()
    expect(screen.queryByText(loading)).toBeNull()
    expect(screen.queryByLabelText('Логин')).toBeNull()
  })

  // allureid: e85c6ac7-26e5-4807-af0f-b7bcdc4affca
  it('F23 · после входа отклоняет внешний адрес из состояния навигации', async () => {
    // Given
    let signedIn = false
    transport(() => signedIn ? profile() : anonymous(), () => {
      signedIn = true
      return profile()
    })
    open({ pathname: '/login', state: { returnTo: '//external.example/stock' } })
    await advance()
    expect(login()).toBeTruthy()

    // When
    fireEvent.change(screen.getByLabelText('Логин'), { target: { value: 'a' } })
    fireEvent.change(screen.getByLabelText('Пароль'), { target: { value: 'test-password' } })
    fireEvent.click(screen.getByRole('button', { name: 'Войти' }))
    await advance()

    // Then
    expect(screen.getByLabelText('Адрес тестовой страницы').textContent).toBe(stock)
    expect(avatar().title).toBe(profileA.full_name)
  })

  // allureid: f32cafaf-1e0d-443c-a226-50e4229f2151
  it('F25 · второй цикл имеет собственную границу в 30 секунд', async () => {
    // Given
    transport(unavailable)
    open()
    await advance(30_000)
    await advance(11_000)

    // When
    fireEvent.click(retry())
    await advance(29_999)

    // Then
    expectLoading()
    await advance(1)
    expect(screen.getByRole('alert').textContent).toContain(offline)
    expect(retry()).toBeTruthy()
  })
})

// allureid: d6458553-85e3-48ba-a9c8-085f166963c0
it('F26 · ошибка товарооборота и повтор остаются в рабочем разделе Яндекс Маркета', async () => {
  // Given
  let turnoverReads = 0
  const secondRead = answerLater()
  const context = answerLater()
  network(url => {
    if (url.pathname === '/api/auth/session') return profile()
    if (url.pathname === '/static/checkstock-ui/api/ui/feature-toggles') {
      return Response.json({ toggles: [{ key: 'redirect_yandex_economics_to_react', enabled: true }] })
    }
    if (url.pathname === contextPath) return context.promise
    if (url.pathname === turnoverPath) {
      turnoverReads++
      if (turnoverReads === 1) return unavailable()
      if (turnoverReads === 2) return secondRead.promise
      return turnovers([{ ...a, economics_7d: { turnover: 20 } }])
    }
    return undefined
  })

  // When
  open(yandexPage)
  const alert = await screen.findByRole('alert', {}, { timeout: 2_500 })

  // Then
  expect(alert.textContent).toContain('Не удалось загрузить данные Яндекс Маркета')
  const scene = screen.getByRole('img', { name: 'Курьер ищет коробку на складе' })
  fireEvent.click(screen.getByRole('checkbox', { name: 'Приостановить анимацию' }))
  expect(turnoverReads).toBe(1)
  expect(avatar().title).toBe(profileA.full_name)
  expect(screen.queryByText(offline)).toBeNull()
  expect(screen.queryByLabelText('Логин')).toBeNull()
  const button = within(alert).getByRole('button', { name: 'Повторить' })
  const message = alert.textContent
  fireEvent.click(button)
  expect(scene.isConnected).toBe(true)
  expect(screen.queryByRole('table')).toBeNull()
  expect(retry()).toBe(button)
  expect(button.hasAttribute('disabled')).toBe(true)
  expect(screen.getByRole('alert').textContent).toBe(message)
  // When
  await act(async () => { secondRead.resolve(unavailable()) })
  fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'Маяк' } })

  // Then
  expect.soft(retry().hasAttribute('disabled')).toBe(false)
  expect.soft(screen.getByRole<HTMLInputElement>('checkbox', { name: 'Приостановить анимацию' }).checked).toBe(true)
  expect.soft(scene.isConnected).toBe(true)
  await act(async () => { context.resolve(Response.json({ stores })) })
  fireEvent.click(retry())
  expect(await screen.findByRole('button', { name: aName }, { timeout: 2_000 })).toBeTruthy()
  expect(scene.isConnected).toBe(false)
  expect(avatar().title).toBe(profileA.full_name)
  expect(turnoverReads).toBe(3)
})
