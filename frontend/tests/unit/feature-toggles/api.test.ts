import { act } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import {
  adminPath, catalog, connectWith, flags, installTransport, personalPath, profile,
  renderValue, toggleApi, toggleStore, transport,
} from './harness'

installTransport()

// allureid: 8ceb9251-4089-4114-9b10-d98a6fe48d20
it('читает личные значения через UI-прокси с cookie', async () => {
  // Given
  const { getFeatureToggles } = toggleApi
  transport.mockResolvedValueOnce(flags(true))
  // When
  const result = await getFeatureToggles()
  // Then
  expect(transport).toHaveBeenCalledWith(personalPath, expect.objectContaining({ credentials: 'same-origin' }))
  expect(result).toEqual([{ key: 'alpha', enabled: true }])
})

// allureid: 76d56cf5-e4ef-450f-b989-f97ceba075f2
it('читает административный каталог через UI-прокси', async () => {
  // Given
  const { getFeatureToggleAdmin } = toggleApi
  transport.mockResolvedValueOnce(Response.json(catalog))
  // When
  const result = await getFeatureToggleAdmin()
  // Then
  expect(transport).toHaveBeenCalledWith(adminPath, expect.objectContaining({ credentials: 'same-origin' }))
  expect(result).toEqual(catalog)
})

// allureid: e3c2caaa-3433-4c66-9efb-d3b774e5cc31
it('записывает указанный флаг методом PUT с JSON и cookie', async () => {
  // Given
  const { saveFeatureToggle } = toggleApi
  const assignment = { ...catalog.toggles[0], enabled_user_ids: [2, 3] }
  transport.mockResolvedValueOnce(Response.json(assignment))
  // When
  const result = await saveFeatureToggle('alpha', [2, 3])
  // Then
  expect(transport).toHaveBeenCalledWith(adminPath + '/alpha', expect.objectContaining({
    method: 'PUT', body: JSON.stringify({ enabled_user_ids: [2, 3] }), credentials: 'same-origin',
  }))
  expect(result).toEqual(assignment)
})

// allureid: a8fb263b-5e76-4718-9292-96562653b3f5
it('выключает флаги и перепроверяет текущую сессию после 401', async () => {
  // Given
  const value = renderValue()
  await connectWith(flags(true))
  expect(value.current).toBe(true)
  transport.mockResolvedValueOnce(new Response(null, { status: 401 }))
  transport.mockResolvedValueOnce(Response.json(profile(2)))
  // When
  await act(async () => toggleStore().refresh())
  // Then
  expect(value.current).toBe(false)
  expect(transport).toHaveBeenCalledWith('/api/auth/session', expect.anything())
})

describe('ошибки записи API', () => {
  it.each([
    // allureid: 63ba5434-78e0-46df-831f-c0cf01f3ba66
    { status: 403, reason: 'нет доступа' },
    // allureid: 06b24b3a-bb4e-40e7-914c-130faf5e1324
    { status: 404, reason: 'ключ исчез' },
    // allureid: 5f882362-b9d0-480a-9a93-46fff04a0388
    { status: 422, reason: 'ошибка валидации' },
  ])('отклоняет ответ $status, $reason', async ({ status }) => {
    // Given
    const { saveFeatureToggle } = toggleApi
    transport.mockResolvedValueOnce(new Response(null, { status }))
    // When
    const saving = saveFeatureToggle('alpha', [2])
    // Then
    await expect(saving).rejects.toMatchObject({ status })
  })
})

describe('сбой личного чтения', () => {
  it.each([
    // allureid: e1fd857f-9727-4a3d-acd7-f0ccc0b2a8de
    { reason: 'ответ сервера 500', respond: () => Promise.resolve(new Response(null, { status: 500 })) },
    // allureid: 2a0df69d-2dec-4469-8e54-0c4cdb1caf80
    { reason: 'сеть недоступна', respond: () => Promise.reject(new TypeError('Network unavailable')) },
    // allureid: 430ffc7d-76af-4a1f-9f35-acbc9452d9b5
    { reason: 'невалидный JSON', respond: () => Promise.resolve(new Response('{')) },
    // allureid: 780ce731-6d09-492b-a7bb-bb910cea3674
    { reason: 'строковое значение флага', respond: () => Promise.resolve(Response.json({
      toggles: [{ key: 'alpha', enabled: 'true' }],
    })) },
  ])('сбрасывает включённый флаг после ошибки чтения — $reason', async ({ respond }) => {
    // Given
    const value = renderValue()
    await connectWith(flags(true))
    expect(value.current).toBe(true)
    transport.mockImplementationOnce(respond)
    // When
    await act(async () => toggleStore().refresh())
    // Then
    expect(value.current).toBe(false)
  })
})
