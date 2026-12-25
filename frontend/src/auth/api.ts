import { fetchApi } from '../browser-api'
import { legacyPageUrl } from '../legacy-navigation'

export interface SessionProfile {
  readonly id: number
  readonly full_name: string
  readonly first_store_slug: string | null
}

export class AuthHttpError extends Error {
  readonly status: number
  readonly detail: unknown

  constructor(status: number, detail?: unknown) {
    super(`Auth request failed with HTTP ${status}`)
    this.status = status
    this.detail = detail
  }
}

async function request(endpoint: 'session' | 'login' | 'logout', options?: RequestInit) {
  const response = await fetchApi(legacyPageUrl(`/api/auth/${endpoint}`).href, options)
  if (!response.ok) {
    const body: unknown = response.headers.get('Content-Type')?.split(';', 1)[0].trim().toLowerCase() === 'application/json'
      ? await response.json().catch(() => undefined) : undefined
    const detail = typeof body === 'object' && body !== null && 'detail' in body ? body.detail : undefined
    throw new AuthHttpError(response.status, detail)
  }
  return response
}

async function profileFrom(response: Response): Promise<SessionProfile> {
  const profile: unknown = await response.json()
  if (
    typeof profile === 'object' &&
    profile !== null &&
    'id' in profile &&
    typeof profile.id === 'number' &&
    Number.isSafeInteger(profile.id) &&
    profile.id > 0 &&
    'full_name' in profile &&
    typeof profile.full_name === 'string' &&
    'first_store_slug' in profile &&
    (profile.first_store_slug === null || typeof profile.first_store_slug === 'string')
  ) {
    return { id: profile.id, full_name: profile.full_name, first_store_slug: profile.first_store_slug }
  }
  throw new Error('Unexpected session response')
}

export async function fetchSession(signal: AbortSignal) {
  return profileFrom(await request('session', { signal }))
}

export async function createSession(login: string, password: string) {
  return profileFrom(
    await request('login', {
      method: 'POST',
      body: JSON.stringify({ login, password }),
    }),
  )
}

export async function removeSession() {
  const response = await request('logout', { method: 'POST' })
  if (response.status !== 204) {
    throw new Error('Unexpected logout response')
  }
}
