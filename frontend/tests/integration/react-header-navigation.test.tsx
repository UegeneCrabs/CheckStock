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

// allureid: a5e78021-42a7-43da-b58a-db8ad4459cc5
it('Escape по одному уровню возвращает фокус вплоть до кнопки Меню', async () => {
  // Given
  vi.stubGlobal('matchMedia', (query: string) => ({
    matches: query.includes('max-width: 800px'), addEventListener() {}, removeEventListener() {},
  }))
  render(
    <MemoryRouter initialEntries={['/stock']}>
      <Header profile={{ id: 2, full_name: 'Анна Иванова', first_store_slug: null }} onLogout={async () => {}} pending={false} />
    </MemoryRouter>,
  )
  const button = (name: string) => screen.getByRole('button', { name, exact: true })
  const menu = button('Меню')

  // When
  menu.focus()
  await userEvent.keyboard('{Enter}{Tab}{Tab}{Tab}')
  expect(document.activeElement).toBe(button('Аналитика'))
  await userEvent.keyboard(' {Tab}{Enter}{Tab}')
  expect(document.activeElement?.textContent).toBe('Анализатор')

  // Then
  for (const trigger of [button('Ozon'), button('Аналитика'), menu]) {
    expect(trigger.getAttribute('aria-expanded')).toBe('true')
    await userEvent.keyboard('{Escape}')
    expect(document.activeElement).toBe(trigger)
    expect(trigger.getAttribute('aria-expanded')).toBe('false')
  }
  expect(screen.queryByRole('navigation')).toBeNull()
})

// allureid: c42e8ce6-2746-4435-ac29-e217b47e0f99
it('площадки аналитики раскрываются независимо и сбрасываются при закрытии группы', async () => {
  // Given
  vi.stubGlobal('matchMedia', () => ({ matches: false, addEventListener() {}, removeEventListener() {} }))
  render(
    <MemoryRouter initialEntries={['/stock']}>
      <Header profile={{ id: 2, full_name: 'Анна Иванова', first_store_slug: null }} onLogout={async () => {}} pending={false} />
    </MemoryRouter>,
  )
  const user = userEvent.setup()
  const button = (name: string) => screen.getByRole('button', { name, exact: true })
  await user.click(button('Аналитика'))

  // When
  for (const name of ['Ozon', 'WB', 'ЯМ']) await user.click(button(name))

  // Then
  expect(screen.getAllByRole('group')).toHaveLength(3)
  await user.keyboard('{Tab}{Escape}')
  expect(document.activeElement).toBe(button('ЯМ'))
  expect(screen.getAllByRole('group')).toHaveLength(2)
  await user.click(button('WB'))
  expect(screen.getByRole('group', { name: 'Ozon' })).toBeTruthy()
  await user.click(button('Отчёты'))
  await user.click(button('Аналитика'))
  expect(screen.queryAllByRole('group')).toHaveLength(0)
})
