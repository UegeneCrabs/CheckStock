import { act } from '@testing-library/react'
import { expect, it } from 'vitest'
import { useSession } from '../../../src/auth/session'
import {
  catalog, connectWith, deferredResponse, flags, installTransport, logoutPath, personalPath, profile, sessionPath,
  renderValue, signIn, toggleApi, toggleStore, transport,
} from './harness'

installTransport()

// allureid: 51305e02-c00b-4848-bed4-6855183a5bb2
it('выключает флаг до получения ответа logout', async () => {
  // Given
  const value = renderValue()
  await connectWith(flags(true))
  const pending = deferredResponse()
  transport.mockReturnValueOnce(pending.promise)
  // When
  let exiting!: Promise<void>
  act(() => { exiting = useSession.getState().logout() })
  // Then
  expect(value.current).toBe(false)
  expect(transport).toHaveBeenLastCalledWith(logoutPath, expect.anything())
  await act(async () => { pending.resolve(new Response(null, { status: 204 })); await exiting })
})

// allureid: 39981048-cba6-484f-91d5-bc6eda8038ec
it('восстанавливает флаг после ошибки logout только после нового чтения', async () => {
  // Given
  const value = renderValue()
  await connectWith(flags(true))
  const reread = deferredResponse()
  transport.mockResolvedValueOnce(new Response(null, { status: 500 })).mockReturnValueOnce(reread.promise)
  // When
  await act(async () => { await expect(useSession.getState().logout()).rejects.toMatchObject({ status: 500 }) })
  expect(value.current).toBe(false)
  await act(async () => { reread.resolve(flags(true)) })
  // Then
  expect(value.current).toBe(true)
})

// allureid: ab42ae33-0825-40ed-bfbd-97d1961e2400
it('очищает флаги A при установлении сессии B до её чтения', async () => {
  // Given
  const value = renderValue()
  await connectWith(flags(true))
  expect(value.current).toBe(true)
  const next = deferredResponse()
  transport.mockReturnValueOnce(next.promise)
  // When
  act(() => { signIn(3) })
  // Then
  expect(value.current).toBe(false)
  await act(async () => { next.resolve(flags(false)) })
})

// allureid: 49398a54-d22b-4987-acd2-57f46aad5a14
it('игнорирует позднее успешное чтение сессии A после входа B', async () => {
  // Given
  const value = renderValue()
  const old = deferredResponse()
  transport.mockReturnValueOnce(old.promise)
  act(() => { signIn() })
  await connectWith(flags(false), 3)
  // When
  await act(async () => { old.resolve(flags(true)) })
  // Then
  expect(value.current).toBe(false)
  expect(useSession.getState().session).toMatchObject({ profile: { id: 3 } })
})

// allureid: cb461964-e6bf-4d61-ab7e-edcaa443e39d
it('игнорирует позднее чтение предыдущего входа под тем же ID', async () => {
  // Given
  const value = renderValue()
  const old = deferredResponse()
  transport.mockReturnValueOnce(old.promise)
  act(() => { signIn() })
  transport.mockResolvedValueOnce(new Response(null, { status: 204 }))
  await act(async () => useSession.getState().logout())
  transport.mockResolvedValueOnce(Response.json(profile(2))).mockResolvedValueOnce(flags(false))
  await act(async () => useSession.getState().login('a', 'test-password'))
  // When
  await act(async () => { old.resolve(flags(true)) })
  // Then
  expect(value.current).toBe(false)
  expect(useSession.getState().session).toMatchObject({ profile: { id: 2 } })
  expect(transport.mock.calls.filter(([url]) => url === personalPath)).toHaveLength(2)
})

// allureid: 16d9f955-15b8-4fda-88a5-abfcc5cce30e
it('игнорирует поздний 401 прежней сессии без перепроверки новой', async () => {
  // Given
  const value = renderValue()
  const old = deferredResponse()
  transport.mockReturnValueOnce(old.promise)
  act(() => { signIn() })
  await connectWith(flags(true), 3)
  // When
  await act(async () => { old.resolve(new Response(null, { status: 401 })) })
  // Then
  expect(value.current).toBe(true)
  expect(useSession.getState().session).toMatchObject({ profile: { id: 3 } })
  expect(transport).not.toHaveBeenCalledWith(sessionPath, expect.anything())
})

// allureid: f8b3bb8e-d664-4742-9326-8b0713eb1261
it('сохраняет результат более свежего чтения одной сессии', async () => {
  // Given
  const value = renderValue()
  const old = deferredResponse()
  transport.mockReturnValueOnce(old.promise)
  act(() => { signIn() })
  transport.mockResolvedValueOnce(flags(false))
  // When
  await act(async () => toggleStore().refresh())
  await act(async () => { old.resolve(flags(true)) })
  // Then
  expect(value.current).toBe(false)
  expect(transport).toHaveBeenCalledTimes(2)
})

// allureid: f23fb084-6a60-448d-9430-8e7ec97651c3
it('сохраняет подтверждённое снятие назначения после запоздалого чтения', async () => {
  // Given
  const value = renderValue()
  await connectWith(flags(true), 1)
  expect(value.current).toBe(true)
  const old = deferredResponse()
  transport.mockReturnValueOnce(old.promise)
  act(() => { void toggleStore().refresh() })
  const assignment = { ...catalog.toggles[0], enabled_user_ids: [] }
  transport.mockResolvedValueOnce(Response.json(assignment))
  // When
  const scope = toggleStore().scope
  await act(async () => {
    toggleStore().applyAssignment(scope, await toggleApi.saveFeatureToggle('alpha', []))
  })
  await act(async () => { old.resolve(flags(true)) })
  // Then
  expect(value.current).toBe(false)
})

// allureid: fb2fc663-7a5e-4330-a091-c6cbda49c13e
it('получает другие флаги, если сохранение прервало начальное чтение', async () => {
  // Given
  const alpha = renderValue('alpha')
  const beta = renderValue('beta')
  const initial = deferredResponse()
  const fresh = deferredResponse()
  const assignment = { ...catalog.toggles[0], enabled_user_ids: [1] }
  transport.mockReturnValueOnce(initial.promise)
  act(() => { signIn(1) })
  const scope = toggleStore().scope
  if (!scope) throw new Error('Ожидалась сессия администратора')
  transport.mockResolvedValueOnce(Response.json(assignment)).mockReturnValueOnce(fresh.promise)

  // When
  await act(async () => { await toggleStore().saveAssignment(scope, 'alpha', [1]) })
  expect(alpha.current).toBe(true)
  await act(async () => {
    fresh.resolve(Response.json({ toggles: [{ key: 'alpha', enabled: true }, { key: 'beta', enabled: true }] }))
  })
  await act(async () => {
    initial.resolve(Response.json({ toggles: [{ key: 'alpha', enabled: false }, { key: 'beta', enabled: true }] }))
  })

  // Then
  expect(alpha.current).toBe(true)
  expect(beta.current).toBe(true)
})

// allureid: c79a4993-f7a5-4125-b46b-c26e791ba54e
it('хранит персональные флаги только в памяти', async () => {
  // Given
  const value = renderValue()
  await connectWith(flags(true))
  expect(value.current).toBe(true)
  expect(window.localStorage.length).toBe(0)
  transport.mockResolvedValueOnce(new Response(null, { status: 204 }))
  // When
  await act(async () => useSession.getState().logout())
  // Then
  expect(value.current).toBe(false)
  expect(window.localStorage.length).toBe(0)
})
