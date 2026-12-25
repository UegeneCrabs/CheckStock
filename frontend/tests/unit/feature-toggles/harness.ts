import { act, cleanup, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, vi } from 'vitest'
import { useSession } from '../../../src/auth/session'
import type { SessionProfile } from '../../../src/auth/api'
import { useFeatureToggleStore } from '../../../src/feature-toggles/store'
import { useFeatureToggle } from '../../../src/feature-toggles/useFeatureToggle'

export * as toggleApi from '../../../src/feature-toggles/api'
export { useFeatureToggle, useFeatureToggleRefresh } from '../../../src/feature-toggles/useFeatureToggle'

export function toggleStore() {
  return useFeatureToggleStore.getState()
}

const origin = 'http://localhost:8000'
export const personalPath = origin + '/static/checkstock-ui/api/ui/feature-toggles'
export const adminPath = origin + '/static/checkstock-ui/api/admin/feature-toggles'
export const sessionPath = origin + '/api/auth/session'
export const logoutPath = origin + '/api/auth/logout'
export const transport = vi.fn<typeof fetch>()

export const profile = (id: number): SessionProfile => ({ id, full_name: `Пользователь ${id}`, first_store_slug: null })
export const catalog = {
  users: [{ id: 2, full_name: 'Пользователь A', login: 'a', is_active: true }],
  toggles: [{ key: 'alpha', name: 'Alpha', description: 'Описание', page: 'Остатки', enabled_user_ids: [2] }],
}

export function flags(enabled: boolean) {
  return Response.json({ toggles: [{ key: 'alpha', enabled }] })
}

export function deferredResponse() {
  let resolve!: (response: Response) => void
  const promise = new Promise<Response>((complete) => { resolve = complete })
  return { promise, resolve }
}

export function signIn(id = 2) {
  useSession.setState({ session: { status: 'authenticated', profile: profile(id) } })
}

export function renderValue(key = 'alpha') {
  return renderHook(() => useFeatureToggle(key)).result
}

export async function connectWith(response: Response, id = 2) {
  transport.mockResolvedValueOnce(response)
  await act(async () => { signIn(id) })
}

export function installTransport() {
  beforeEach(() => {
    transport.mockReset()
    transport.mockImplementation(async (input) => { throw new Error(`Unexpected request: ${String(input)}`) })
    vi.stubGlobal('fetch', transport)
    vi.stubEnv('VITE_CHECKSTOCK_LEGACY_ORIGIN', origin)
    window.localStorage.clear()
    useSession.setState({ session: { status: 'anonymous' }, pending: false })
  })

  afterEach(() => {
    cleanup()
    useSession.setState({ session: { status: 'anonymous' }, pending: false })
    vi.unstubAllGlobals()
    vi.unstubAllEnvs()
  })
}
