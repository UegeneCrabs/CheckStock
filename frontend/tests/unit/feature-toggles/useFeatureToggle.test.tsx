import { act, fireEvent, render, screen } from '@testing-library/react'
import { Link, MemoryRouter, Route, Routes } from 'react-router'
import { expect, it } from 'vitest'
import {
  catalog, connectWith, deferredResponse, flags, installTransport, personalPath, profile, renderValue,
  signIn, toggleApi, toggleStore, transport, useFeatureToggle, useFeatureToggleRefresh,
} from './harness'

installTransport()

// allureid: 6a95d864-870e-4393-92b2-a04fffcd125b
it('возвращает false до первого ответа', async () => {
  // Given
  const value = renderValue()
  const pending = deferredResponse()
  transport.mockReturnValueOnce(pending.promise)
  // When
  act(() => { signIn() })
  // Then
  expect(value.current).toBe(false)
  await act(async () => { pending.resolve(flags(true)) })
})

it.each([
  // allureid: 0d2e938a-230e-47f8-9ed3-cffdecc93b4c
  { reason: 'пустой каталог', key: 'alpha', respond: () => Response.json({ toggles: [] }), expected: false },
  // allureid: a875ca6b-88ea-4cc5-a6f0-ae7a32a4968a
  { reason: 'неизвестный ключ', key: 'missing', respond: () => flags(true), expected: false },
  // allureid: 052664dc-7d6c-4745-9b2a-4963ee513908
  { reason: 'отсутствие назначения', key: 'alpha', respond: () => flags(false), expected: false },
  // allureid: 5876626e-5ba0-45f2-aa79-b0ba071f3538
  { reason: 'наличие назначения', key: 'alpha', respond: () => flags(true), expected: true },
])('вычисляет значение флага — $reason', async ({ key, respond, expected }) => {
  // Given
  const value = renderValue(key)
  // When
  await connectWith(respond())
  // Then
  expect(value.current).toBe(expected)
})

// allureid: 370671e4-8a5a-48ad-a126-328f82fbe1a6
it('восстанавливает значение после успешного повторного чтения', async () => {
  // Given
  const value = renderValue()
  await connectWith(flags(true))
  expect(value.current).toBe(true)
  // When
  transport.mockResolvedValueOnce(new Response(null, { status: 500 }))
  await act(async () => toggleStore().refresh())
  expect(value.current).toBe(false)
  transport.mockResolvedValueOnce(flags(true))
  await act(async () => toggleStore().refresh())
  // Then
  expect(value.current).toBe(true)
})

function renderRoutes() {
  function Probe({ name }: { name: string }) {
    return <output aria-label={name}>{String(useFeatureToggle('alpha'))}</output>
  }
  function RoutesWithRefresh() {
    useFeatureToggleRefresh()
    return (
      <>
        <Link to="/second">Второй маршрут</Link>
        <Probe name="Общий потребитель" />
        <Routes>
          <Route path="/" element={<Probe name="Первый маршрут" />} />
          <Route path="/second" element={<Probe name="Второй потребитель" />} />
        </Routes>
      </>
    )
  }
  render(<MemoryRouter><RoutesWithRefresh /></MemoryRouter>)
}

// allureid: fd202023-3a88-49c2-9b77-03abaeb4c7ed
it('обновляет оба потребителя после перехода на другой маршрут', async () => {
  // Given
  let enabled = false
  const rechecking = deferredResponse()
  transport.mockImplementation(async (url) => {
    if (url === '/api/auth/session') return rechecking.promise
    expect(url).toBe(personalPath)
    return flags(enabled)
  })
  renderRoutes()
  await act(async () => { signIn() })
  expect(screen.getByLabelText('Первый маршрут').textContent).toBe('false')
  // When
  enabled = true
  await act(async () => { fireEvent.click(screen.getByRole('link', { name: 'Второй маршрут' })) })
  expect(transport).toHaveBeenLastCalledWith('/api/auth/session', expect.anything())
  expect(screen.getByLabelText('Второй потребитель').textContent).toBe('false')
  await act(async () => { rechecking.resolve(Response.json(profile(2))) })
  // Then
  expect(screen.getByLabelText('Общий потребитель').textContent).toBe('true')
  expect(screen.getByLabelText('Второй потребитель').textContent).toBe('true')
})

// allureid: 6a0d8437-da7c-470e-865d-08187dda02d3
it('обновляет показ при возврате фокуса', async () => {
  // Given
  renderRoutes()
  await connectWith(flags(true))
  expect(screen.getByLabelText('Общий потребитель').textContent).toBe('true')
  const rechecking = deferredResponse()
  transport.mockReturnValueOnce(rechecking.promise).mockResolvedValueOnce(flags(false))
  // When
  act(() => {
    fireEvent.blur(window)
    fireEvent.focus(window)
    fireEvent(document, new Event('visibilitychange'))
  })
  expect(transport).toHaveBeenLastCalledWith('/api/auth/session', expect.anything())
  expect(transport.mock.calls.filter(([url]) => url === personalPath)).toHaveLength(1)
  await act(async () => { rechecking.resolve(Response.json(profile(2))) })
  // Then
  expect(screen.getByLabelText('Общий потребитель').textContent).toBe('false')
  expect(transport.mock.calls.filter(([url]) => url === personalPath)).toHaveLength(2)
})

it.each([
  // allureid: d86bf87a-82ad-4e70-a082-d90374c9180a
  { recipient: 1, expected: true },
  // allureid: 3821019a-a4b6-4181-bad6-dd1752da198b
  { recipient: 2, expected: false },
])('обновляет текущих потребителей после назначения пользователю $recipient', async ({ recipient, expected }) => {
  // Given
  const first = renderValue()
  const second = renderValue()
  await connectWith(flags(false), 1)
  const assignment = { ...catalog.toggles[0], enabled_user_ids: [recipient] }
  transport.mockResolvedValueOnce(Response.json(assignment))
  // When
  const scope = toggleStore().scope
  await act(async () => {
    toggleStore().applyAssignment(scope, await toggleApi.saveFeatureToggle('alpha', [recipient]))
  })
  // Then
  expect(first.current).toBe(expected)
  expect(second.current).toBe(expected)
})
