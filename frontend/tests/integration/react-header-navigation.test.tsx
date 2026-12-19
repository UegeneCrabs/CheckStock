import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, expect, it, vi } from 'vitest'
import { Header } from '../../src/layout/Header'

afterEach(() => {
  cleanup()
  vi.unstubAllEnvs()
  vi.unstubAllGlobals()
})

// allureid: 124831d9-37a5-40e3-8d4d-8dc3ae74ac93
it('открывает страницы API, админки, интеграций и профиля на настроенном origin FastAPI', async () => {
  // Given
  const legacy = 'https://legacy.example.test'
  vi.stubEnv('VITE_CHECKSTOCK_LEGACY_ORIGIN', legacy)
  vi.stubGlobal('matchMedia', () => ({ addEventListener: () => {}, removeEventListener: () => {} }))
  render(
    <MemoryRouter initialEntries={['/stock']}>
      <Header profile={{ id: 1, full_name: 'Администратор', first_store_slug: null }} onLogout={async () => {}} pending={false} />
    </MemoryRouter>,
  )

  // When
  await userEvent.click(screen.getByRole('button', { name: 'API и интеграции' }))

  // Then
  const paths = {
    'API-ключи': '/ai-agents/keys',
    'Каталог API': '/ai-agents/catalog',
    'Инструкция ИИ': '/ai-agents/instructions',
    'ChatGPT': '/ai-agents/gpt',
    'Claude / MCP': '/ai-agents/claude',
    'ChatGPT / MCP': '/ai-agents/gpt-mcp',
    'Админ-панель': '/admin',
    'Интеграции и выгрузки': '/admin/integrations',
    'Открыть профиль пользователя': '/profile',
  }
  for (const [name, path] of Object.entries(paths)) {
    expect(screen.getByRole('link', { name, exact: true }).getAttribute('href')).toBe(legacy + path)
  }
})
