import { act, cleanup, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ReactNode } from 'react'
import { Link, MemoryRouter, useLocation } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../../src/App'
import { useSession } from '../../src/auth/session'
import { requestPath } from '../fixtures/request-path'

const adminPath = '/admin/feature-toggles'
const adminApi = '/static/checkstock-ui/api/admin/feature-toggles'
const personalApi = '/static/checkstock-ui/api/ui/feature-toggles'
const adminHeading = 'Управление фичами'
const userA = 'Пользователь A (a)'
const userB = 'Пользователь B (b)'
const probeLabel = 'Тестовая фича alpha'

const users = [
  { id: 1, full_name: 'Администратор', login: 'admin', is_active: true },
  { id: 2, full_name: 'Пользователь A', login: 'a', is_active: true },
  { id: 3, full_name: 'Пользователь B', login: 'b', is_active: true },
  { id: 4, full_name: 'Пользователь 4', login: 'inactive', is_active: false },
]

function toggle(key: 'alpha' | 'beta', enabledUserIds: number[] = []) {
  return {
    key,
    name: key === 'alpha' ? 'Alpha' : 'Beta',
    description: 'Проверка персонального назначения',
    page: 'Остатки и поставки',
    enabled_user_ids: enabledUserIds,
  }
}

function catalog(...toggles: ReturnType<typeof toggle>[]) {
  return Response.json({ users, toggles })
}

function httpError(status: number) {
  return Response.json({ detail: 'Request failed' }, { status })
}

interface MockOptions {
  userId?: number | null
  sessionStatus?: number
  getCatalog?: () => Response | Promise<Response>
  saveAssignments?: (key: 'alpha' | 'beta', userIds: number[]) => Response | Promise<Response>
  personalFlag?: (userId: number) => boolean
}

function stubNetwork(options: MockOptions = {}) {
  let userId = options.userId === undefined ? 1 : options.userId
  function profile() {
    const user = users.find(({ id }) => id === userId)
    if (!user) return Response.json({ detail: 'auth_required' }, { status: 401 })
    return Response.json({ id: user.id, full_name: user.full_name, first_store_slug: null })
  }

  const fetchMock = vi.fn(async (path: string, init?: RequestInit): Promise<Response> => {
    if (path === '/api/auth/session') {
      return options.sessionStatus ? httpError(options.sessionStatus) : profile()
    }
    if (path === '/api/auth/login') {
      const { login } = JSON.parse(String(init?.body)) as { login: string }
      userId = users.find((user) => user.login === login)?.id ?? null
      return profile()
    }
    if (path === '/api/auth/logout') {
      userId = null
      return new Response(null, { status: 204 })
    }
    if (path === personalApi && userId !== null) {
      return Response.json({ toggles: [{ key: 'alpha', enabled: options.personalFlag?.(userId) ?? false }] })
    }
    if (path === adminApi) return options.getCatalog?.() ?? catalog(toggle('alpha'))
    if (path.startsWith(adminApi + '/') && init?.method === 'PUT') {
      const key = path.endsWith('/alpha') ? 'alpha' : 'beta'
      const { enabled_user_ids } = JSON.parse(String(init.body)) as { enabled_user_ids: number[] }
      return options.saveAssignments?.(key, enabled_user_ids) ?? Response.json(toggle(key, enabled_user_ids))
    }
    throw new Error(`Unexpected request ${init?.method ?? 'GET'} ${path}`)
  })

  vi.stubGlobal('fetch', (input: string, init?: RequestInit) => fetchMock(requestPath(input), init))
  return {
    endSession: () => { userId = null },
    catalogReads: () => fetchMock.mock.calls.filter(([path]) => path === adminApi).length,
    personalReads: () => fetchMock.mock.calls.filter(([path]) => path === personalApi).length,
    writes: () => fetchMock.mock.calls
      .filter(([, init]) => init?.method === 'PUT')
      .map(([path, init]) => ({ path, body: JSON.parse(String(init?.body)) as unknown })),
  }
}

function pendingResponse() {
  let resolve!: (response: Response) => void
  const response = new Promise<Response>((complete) => { resolve = complete })
  return { response, finish: (value: Response) => act(async () => resolve(value)) }
}

function CurrentPath() {
  const { pathname, search, hash } = useLocation()
  return <output aria-label="Текущий адрес">{pathname + search + hash}</output>
}

function renderApp(path = adminPath, probe?: ReactNode) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
      <CurrentPath />
      <Link to="/supply-schedule">Тестовый переход к расписанию</Link>
      <Link to="/stock">Тестовый переход к складу</Link>
      {probe}
    </MemoryRouter>,
  )
}

async function login(user: ReturnType<typeof userEvent.setup>, name: string) {
  await user.type(await screen.findByLabelText('Логин'), name)
  await user.type(screen.getByLabelText('Пароль'), 'feature-test-password')
  await user.click(screen.getByRole('button', { name: 'Войти' }))
}

async function findToggle(name = 'Alpha') {
  return within(await screen.findByRole('group', { name }))
}

function saveButton(flag: Awaited<ReturnType<typeof findToggle>>) {
  return flag.getByRole<HTMLButtonElement>('button', { name: /сохранить/i })
}

async function tabTo(user: ReturnType<typeof userEvent.setup>, target: HTMLElement) {
  for (let tabs = 0; tabs < 40 && document.activeElement !== target; tabs++) {
    await user.tab()
  }
  expect(document.activeElement).toBe(target)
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

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('Управление фичами в React', () => {
  // allureid: ecdea35f-e10d-4a28-bd92-9a43422e3ce4
  it('показывает администратору ссылку на управление фичами и открывает каталог', async () => {
    // Given
    const network = stubNetwork()
    const user = userEvent.setup()
    renderApp('/stock')
    const adminLinks = within(await screen.findByRole('banner'))

    // When
    await user.click(adminLinks.getByRole('link', { name: 'Фичи' }))

    // Then
    expect(adminLinks.getByRole('link', { name: 'Админ-панель' })).toBeTruthy()
    expect(adminLinks.getByRole('link', { name: 'Интеграции и выгрузки' })).toBeTruthy()
    expect(await screen.findByRole('heading', { name: adminHeading })).toBeTruthy()
    await findToggle()
    expect(network.catalogReads()).toBe(1)
  })

  // allureid: 7025b45e-4c8f-4f8f-900a-2e94c6a39584
  it('закрывает прямой переход обычного пользователя без запроса каталога', async () => {
    // Given
    const network = stubNetwork({ userId: 2 })

    // When
    renderApp()

    // Then
    expect(await screen.findByText('Нет доступа')).toBeTruthy()
    expect(screen.queryByRole('link', { name: 'Фичи' })).toBeNull()
    expect(network.catalogReads()).toBe(0)
  })

  // allureid: 4ac6cfce-c6ae-49e7-ad54-4806d45eeeff
  it('возвращает после входа на исходный адрес страницы с query и hash', async () => {
    // Given
    stubNetwork({ userId: null })
    const user = userEvent.setup()
    const target = adminPath + '?source=test#toggles'
    renderApp(target)

    // When
    await login(user, 'admin')

    // Then
    expect(await screen.findByRole('heading', { name: adminHeading })).toBeTruthy()
    expect(screen.getByLabelText('Текущий адрес').textContent).toBe(target)
  })

  // allureid: 399966e1-e530-43a8-8cca-7d9eac3b2956
  it('сохраняет ошибку проверки сессии и не запрашивает административные данные', async () => {
    // Given
    vi.useFakeTimers()
    const network = stubNetwork({ sessionStatus: 500 })

    // When
    try {
      renderApp()
      await act(async () => { await vi.advanceTimersByTimeAsync(30_000) })

      // Then
      expect(screen.getByRole('alert').textContent).toBe('Сайт не отвечает')
      expect(network.catalogReads()).toBe(0)
    } finally {
      vi.useRealTimers()
    }
  })

  // allureid: 73a6a850-1588-4e07-b6c5-5cd84fa0676c
  it('показывает загрузку, затем описание флага и статус пользователя', async () => {
    // Given
    const reading = pendingResponse()
    stubNetwork({ getCatalog: () => reading.response })
    renderApp()

    // When
    expect(await screen.findByText('Загружаем фичи…')).toBeTruthy()
    await reading.finish(catalog(toggle('alpha')))

    // Then
    const alpha = await findToggle()
    expect(alpha.getByText('Проверка персонального назначения')).toBeTruthy()
    expect(alpha.getByText(/Остатки и поставки/)).toBeTruthy()
    expect(alpha.getByRole('checkbox', { name: userA })).toBeTruthy()
    expect(alpha.getByRole('checkbox', { name: /Пользователь 4 \(inactive\)/ })).toBeTruthy()
    expect(alpha.getByText(/неактив/i)).toBeTruthy()
  })

  // allureid: d1101bcd-1fa3-4889-b1f8-6eb529189fef
  it('сообщает об отсутствии зарегистрированных флагов', async () => {
    // Given
    stubNetwork({ getCatalog: () => catalog() })

    // When
    renderApp()

    // Then
    expect(await screen.findByText(/зарегистрированных флагов/i)).toBeTruthy()
    expect(screen.queryByRole('button', { name: /сохранить/i })).toBeNull()
  })

  // allureid: eecb1534-3b76-4f16-a51d-c3fad4517a0f
  it('повторно загружает каталог после ошибки чтения', async () => {
    // Given
    const getCatalog = vi.fn(() => catalog(toggle('alpha'))).mockReturnValueOnce(httpError(500))
    const network = stubNetwork({ getCatalog })
    const user = userEvent.setup()
    renderApp()
    expect(await screen.findByText('Не удалось загрузить фичи.')).toBeTruthy()

    // When
    await user.click(screen.getByRole('button', { name: 'Повторить' }))

    // Then
    await findToggle()
    expect(network.catalogReads()).toBe(2)
    expect(screen.queryByText('Не удалось загрузить фичи.')).toBeNull()
  })

  // allureid: d575f2b2-88e7-47da-a5d8-d8405522e5c5
  it('сохраняет выбор только для указанного флага и ждёт подтверждения', async () => {
    // Given
    const saving = pendingResponse()
    const network = stubNetwork({
      getCatalog: () => catalog(toggle('alpha', [3]), toggle('beta')),
      saveAssignments: () => saving.response,
    })
    const user = userEvent.setup()
    renderApp()
    const alpha = await findToggle()
    expect(alpha.getByRole<HTMLInputElement>('checkbox', { name: userB }).checked).toBe(true)

    // When
    await user.click(alpha.getByRole('checkbox', { name: userA }))
    await user.click(alpha.getByRole('checkbox', { name: userB }))
    await user.click(saveButton(alpha))
    expect(alpha.queryByText('Сохранено')).toBeNull()
    await saving.finish(Response.json(toggle('alpha', [2])))

    // Then
    expect(await alpha.findByText('Сохранено')).toBeTruthy()
    expect(network.writes()).toEqual([{ path: adminApi + '/alpha', body: { enabled_user_ids: [2] } }])
    expect(screen.getByRole('group', { name: 'Beta' })).toBeTruthy()
  })

  // allureid: 98f3e5a4-c5e8-4b4a-963a-d52f868b5727
  it('блокирует повторное сохранение пока PUT не завершён', async () => {
    // Given
    const saving = pendingResponse()
    const network = stubNetwork({ saveAssignments: () => saving.response })
    const user = userEvent.setup()
    renderApp()
    const alpha = await findToggle()
    await user.click(alpha.getByRole('checkbox', { name: userA }))

    // When
    await user.click(saveButton(alpha))
    expect(saveButton(alpha).disabled).toBe(true)
    await user.click(saveButton(alpha))
    await saving.finish(Response.json(toggle('alpha', [2])))

    // Then
    expect(network.writes()).toHaveLength(1)
    expect(await alpha.findByText('Сохранено')).toBeTruthy()
  })

  // allureid: 3c9766d3-8ba0-4f86-987b-4e55a1d2df89
  it('отправляет пустой список после снятия всех назначений', async () => {
    // Given
    const network = stubNetwork({ getCatalog: () => catalog(toggle('alpha', [2, 3])) })
    const user = userEvent.setup()
    renderApp()
    const alpha = await findToggle()

    // When
    await user.click(alpha.getByRole('checkbox', { name: userA }))
    await user.click(alpha.getByRole('checkbox', { name: userB }))
    await user.click(saveButton(alpha))

    // Then
    expect(await alpha.findByText('Сохранено')).toBeTruthy()
    expect(network.writes()).toEqual([{ path: adminApi + '/alpha', body: { enabled_user_ids: [] } }])
  })

  // allureid: 5fdc6b18-1819-4bb9-92e0-8cd07b796adb
  it('сохраняет черновик после ошибки записи и даёт повторить PUT', async () => {
    // Given
    const saveAssignments = vi.fn((key: 'alpha' | 'beta', userIds: number[]) => Response.json(toggle(key, userIds)))
      .mockReturnValueOnce(httpError(500))
    const network = stubNetwork({ saveAssignments })
    const user = userEvent.setup()
    renderApp()
    const alpha = await findToggle()
    const checkbox = alpha.getByRole<HTMLInputElement>('checkbox', { name: userA })

    // When
    await user.click(checkbox)
    await user.click(saveButton(alpha))
    expect((await alpha.findByRole('alert')).textContent).toBe('Не удалось сохранить назначения.')
    expect(checkbox.checked).toBe(true)
    expect(alpha.queryByText('Сохранено')).toBeNull()
    await user.click(saveButton(alpha))

    // Then
    expect(await alpha.findByText('Сохранено')).toBeTruthy()
    expect(alpha.queryByRole('alert')).toBeNull()
    expect(network.writes()).toEqual(Array.from({ length: 2 }, () => ({
      path: adminApi + '/alpha',
      body: { enabled_user_ids: [2] },
    })))
  })

  // allureid: 1bc1a594-2c3c-43d3-a345-acc0547e8b1e
  it('сохраняет черновик другого флага без отправки его PUT', async () => {
    // Given
    const network = stubNetwork({ getCatalog: () => catalog(toggle('alpha'), toggle('beta')) })
    const user = userEvent.setup()
    renderApp()
    const alpha = await findToggle()
    const beta = await findToggle('Beta')

    // When
    await user.click(beta.getByRole('checkbox', { name: userB }))
    await user.click(alpha.getByRole('checkbox', { name: userA }))
    await user.click(saveButton(alpha))

    // Then
    expect(await alpha.findByText('Сохранено')).toBeTruthy()
    expect(beta.getByRole<HTMLInputElement>('checkbox', { name: userB }).checked).toBe(true)
    expect(network.writes()).toEqual([{ path: adminApi + '/alpha', body: { enabled_user_ids: [2] } }])
  })

  // allureid: 175c0218-e1cb-4c1a-9a98-7979b42d1c68
  it('открывает вход и скрывает сведения при истечении сессии во время записи', async () => {
    // Given
    const network = stubNetwork({ saveAssignments: () => httpError(401) })
    const user = userEvent.setup()
    renderApp()
    const alpha = await findToggle()

    // When
    await user.click(alpha.getByRole('checkbox', { name: userA }))
    network.endSession()
    await user.click(saveButton(alpha))

    // Then
    expect(await screen.findByRole('heading', { name: 'Вход в РАКЕТУ' })).toBeTruthy()
    expect(screen.queryByRole('group', { name: 'Alpha' })).toBeNull()
    expect(screen.queryByText('Сохранено')).toBeNull()
  })

  // allureid: e0fc540a-f011-4173-acb9-1d819effe264
  it('скрывает каталог при отзыве доступа API во время записи', async () => {
    // Given
    stubNetwork({ saveAssignments: () => httpError(403) })
    const user = userEvent.setup()
    renderApp()
    const alpha = await findToggle()

    // When
    await user.click(alpha.getByRole('checkbox', { name: userA }))
    await user.click(saveButton(alpha))

    // Then
    expect(await screen.findByText('Нет доступа')).toBeTruthy()
    expect(screen.queryByRole('group', { name: 'Alpha' })).toBeNull()
    expect(screen.queryByText('Сохранено')).toBeNull()
  })

  // allureid: cb559b97-47a2-4dda-b0d0-636780e89fcc
  it('игнорирует успех прежней сессии после выхода и входа другого пользователя', async () => {
    // Given
    const saving = pendingResponse()
    const network = stubNetwork({ saveAssignments: () => saving.response })
    const user = userEvent.setup()
    renderApp()
    const alpha = await findToggle()
    await user.click(alpha.getByRole('checkbox', { name: userA }))
    await user.click(saveButton(alpha))

    // When
    await user.click(screen.getByRole('button', { name: 'Выйти' }))
    await login(user, 'a')
    expect(await screen.findByText('Нет доступа')).toBeTruthy()
    await saving.finish(Response.json(toggle('alpha', [2])))

    // Then
    expect(screen.getByText('Нет доступа')).toBeTruthy()
    expect(screen.queryByRole('group', { name: 'Alpha' })).toBeNull()
    expect(screen.queryByText('Сохранено')).toBeNull()
    expect(network.catalogReads()).toBe(1)
  })

  // allureid: 6b110c9d-e43e-4994-9f31-d9948cd3b832
  it('сохраняет блокировку записи после перехода и возврата', async () => {
    // Given
    const saving = pendingResponse()
    let assigned: number[] = []
    const network = stubNetwork({
      getCatalog: () => catalog(toggle('alpha', assigned)),
      saveAssignments: () => saving.response,
    })
    const user = userEvent.setup()
    renderApp()
    const alpha = await findToggle()
    await user.click(alpha.getByRole('checkbox', { name: userA }))
    await user.click(saveButton(alpha))

    // When
    await user.click(screen.getByRole('link', { name: 'Тестовый переход к расписанию' }))
    expect(await screen.findByRole('heading', { name: 'Расписание поставок' })).toBeTruthy()
    expect(screen.queryByText('Сохранено')).toBeNull()
    expect(screen.queryByRole('group', { name: 'Alpha' })).toBeNull()
    await user.click(screen.getByRole('link', { name: 'Фичи' }))
    expect(await screen.findByText('Загружаем фичи…')).toBeTruthy()
    expect(screen.queryByRole('button', { name: /сохранить/i })).toBeNull()
    assigned = [2]
    await saving.finish(Response.json(toggle('alpha', assigned)))

    // Then
    const returned = await findToggle()
    expect(returned.getByRole<HTMLInputElement>('checkbox', { name: userA }).checked).toBe(true)
    expect(screen.queryByText('Сохранено')).toBeNull()
    expect(network.writes()).toHaveLength(1)
  })

  // allureid: fef03178-edf4-4342-9e0b-60a38034c5f6
  it('обновляет хук при переходах и читает значения новой сессии отдельно', async () => {
    // Given
    const { FeatureToggleProbe } = await import('../fixtures/FeatureToggleProbe')
    let enabledForA = false
    const network = stubNetwork({ userId: 2, personalFlag: (id) => id === 2 && enabledForA })
    const user = userEvent.setup()
    renderApp('/stock', <FeatureToggleProbe />)
    const probe = screen.getByLabelText(probeLabel)
    await waitFor(() => expect(network.personalReads()).toBeGreaterThan(0))
    expect(probe.textContent).toBe('выключена')

    // When
    enabledForA = true
    await user.click(screen.getByRole('link', { name: 'Тестовый переход к расписанию' }))
    expect(await screen.findByRole('heading', { name: 'Расписание поставок' })).toBeTruthy()
    await waitFor(() => expect(probe.textContent).toBe('включена'))
    enabledForA = false
    await user.click(screen.getByRole('link', { name: 'Тестовый переход к складу' }))
    expect(await screen.findByRole('heading', { name: /^Остатки$/ })).toBeTruthy()
    await waitFor(() => expect(probe.textContent).toBe('выключена'))
    await user.click(screen.getByRole('button', { name: 'Выйти' }))
    enabledForA = true
    const readsBeforeLogin = network.personalReads()
    await login(user, 'b')

    // Then
    expect((await screen.findByRole('link', { name: 'Открыть профиль пользователя' })).title).toBe('Пользователь B')
    await waitFor(() => expect(network.personalReads()).toBeGreaterThan(readsBeforeLogin))
    expect(probe.textContent).toBe('выключена')
  })

  // allureid: 108165fe-4ef3-4b0e-9cda-b6e1ffa715d7
  it('поддерживает работу с клавиатуры и доступные сообщения состояния', async () => {
    // Given
    const saving = pendingResponse()
    stubNetwork({ saveAssignments: () => saving.response })
    const user = userEvent.setup()
    renderApp()
    const alpha = await findToggle()
    const checkbox = alpha.getByRole<HTMLInputElement>('checkbox', { name: userA })

    // When
    await tabTo(user, alpha.getByRole('searchbox'))
    for (const control of alpha.getAllByRole('checkbox')) {
      await tabTo(user, control)
      if (control === checkbox) await user.keyboard(' ')
    }
    expect(checkbox.checked).toBe(true)
    await tabTo(user, saveButton(alpha))
    await user.keyboard('{Enter}')
    expect(saveButton(alpha).disabled).toBe(true)
    expect(alpha.getByRole('status').textContent).toMatch(/сохраняем/i)
    await saving.finish(httpError(500))

    // Then
    expect((await alpha.findByRole('alert')).textContent).toBe('Не удалось сохранить назначения.')
    expect(saveButton(alpha).disabled).toBe(false)
  })
})
