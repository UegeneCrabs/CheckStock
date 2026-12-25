import { fetchApi, reactDataUrl } from '../browser-api'

interface PersonalFeatureToggle {
  key: string
  enabled: boolean
}

export interface FeatureToggleUser {
  id: number
  full_name: string
  login: string
  is_active: boolean
}

export interface FeatureToggleAssignment {
  key: string
  name: string
  description: string
  page: string
  enabled_user_ids: number[]
}

export interface FeatureToggleCatalog {
  users: FeatureToggleUser[]
  toggles: FeatureToggleAssignment[]
}

const adminPath = '/api/admin/feature-toggles'

export class FeatureToggleHttpError extends Error {
  readonly status: number

  constructor(status: number) {
    super(`Feature toggles request failed with HTTP ${status}`)
    this.status = status
  }
}

async function request(path: string, options?: RequestInit): Promise<unknown> {
  const response = await fetchApi(reactDataUrl(path), options)
  if (!response.ok) throw new FeatureToggleHttpError(response.status)
  return response.json()
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function isUserId(value: unknown): value is number {
  return typeof value === 'number' && Number.isSafeInteger(value) && value > 0
}

function isPersonalFeatureToggle(value: unknown): value is PersonalFeatureToggle {
  return isRecord(value) && typeof value.key === 'string' && typeof value.enabled === 'boolean'
}

function isFeatureToggleUser(value: unknown): value is FeatureToggleUser {
  return isRecord(value) && isUserId(value.id) && typeof value.full_name === 'string' &&
    typeof value.login === 'string' && typeof value.is_active === 'boolean'
}

function isFeatureToggleAssignment(value: unknown): value is FeatureToggleAssignment {
  return isRecord(value) && typeof value.key === 'string' && typeof value.name === 'string' &&
    typeof value.description === 'string' && typeof value.page === 'string' &&
    Array.isArray(value.enabled_user_ids) && value.enabled_user_ids.every(isUserId)
}

export async function getFeatureToggles(signal?: AbortSignal): Promise<PersonalFeatureToggle[]> {
  const data = await request('/api/ui/feature-toggles', { signal })
  if (!isRecord(data) || !Array.isArray(data.toggles) || !data.toggles.every(isPersonalFeatureToggle)) {
    throw new Error('Unexpected personal feature toggles response')
  }
  return data.toggles
}

export async function getFeatureToggleAdmin(signal?: AbortSignal): Promise<FeatureToggleCatalog> {
  const data = await request(adminPath, { signal })
  if (
    !isRecord(data) || !Array.isArray(data.users) || !data.users.every(isFeatureToggleUser) ||
    !Array.isArray(data.toggles) || !data.toggles.every(isFeatureToggleAssignment)
  ) {
    throw new Error('Unexpected feature toggles catalog')
  }
  return { users: data.users, toggles: data.toggles }
}

export async function saveFeatureToggle(key: string, userIds: readonly number[]): Promise<FeatureToggleAssignment> {
  const data = await request(`${adminPath}/${encodeURIComponent(key)}`, {
    method: 'PUT',
    body: JSON.stringify({ enabled_user_ids: userIds }),
  })
  if (!isFeatureToggleAssignment(data) || data.key !== key) {
    throw new Error('Unexpected feature toggle assignment')
  }
  return data
}
