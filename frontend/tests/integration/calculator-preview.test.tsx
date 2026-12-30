import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { Calculator as YandexCalculator } from '../../src/yandex-economics/Calculator'
import { EconomicsBlocks } from '../../src/yandex-economics/EconomicsBlocks'
import type { HistoryDay } from '../../src/yandex-economics/api'
import { calculatorPreview } from '../../src/yandex-economics/calculatorPreview'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

const identity = {store_slug: 'demo', article: 'A-17'}
const labels = ['Чистая прибыль на штуку', 'Маржинальность', 'ROI', 'Общий ДРР', 'Целевая цена']

function expectSummary(values: string[]) {
  const panel = screen.getByRole('complementary')
  expect([...panel.children].map(row => row.firstElementChild?.textContent)).toEqual(labels)
  expect([...panel.children].map(row => row.querySelector('strong, button')?.textContent)).toEqual(values)
}

// allureid: 81a4896c-c277-4426-a408-d4be60b31e50
test('ЯМ показывает общий ДРР из рекламы за период независимо от планового ДРР', () => {
  // Given
  const [calculation] = calculatorPreview(identity).calculations
  const renderCard = (drr: number | null) => <YandexCalculator detailed preview
    calculation={{...calculation, advertising: {...calculation.advertising, drr}}} />
  const card = render(renderCard(8.25))
  // When
  fireEvent.change(screen.getByRole('textbox', {name: 'ДРР с выкупом'}), {target: {value: '12'}})
  // Then
  expectSummary(['400,00 ₽', '20%', '50%', '8,25%', '—'])
  card.rerender(renderCard(0))
  expectSummary(['400,00 ₽', '20%', '50%', '0%', '—'])
  card.rerender(renderCard(null))
  expectSummary(['400,00 ₽', '20%', '50%', '—', '—'])
})

// allureid: 31aca340-49bb-4110-86a0-0c62891741e1
test('ЯМ сохраняет скидку и категорию до закрытия макета', () => {
  // Given
  const period = calculatorPreview(identity)
  const open = () => render(<EconomicsBlocks calculation={period.calculations[0]} period={period} preview />)
  const toggle = () => fireEvent.click(screen.getByRole('switch', {name: 'Подробный расчёт'}))
  const discount = () => screen.getByRole('textbox', {name: 'Скидка СПП'})
  const category = () => screen.getByRole('combobox', {name: 'Выбор категории'})
  const card = open()
  toggle()

  // When
  fireEvent.change(discount(), {target: {value: '13,5'}})
  fireEvent.focus(category())
  fireEvent.click(screen.getByRole('option', {name: 'Посуда для кухни'}))
  toggle()
  expect(screen.queryByRole('textbox', {name: 'Скидка СПП'})).toBeNull()
  toggle()

  // Then
  expect(discount()).toHaveProperty('value', '13,5')
  expect(category()).toHaveProperty('value', 'Посуда для кухни')
  card.unmount()
  open()
  toggle()
  expect(discount()).toHaveProperty('value', '10')
  expect(category()).toHaveProperty('value', 'Техника для кухни')
})

// allureid: fb25ea49-0b12-4b15-a353-566b0f4b59d6
test('ЯМ показывает настройки только для графика с данными, включая ноль', () => {
  // Given
  const period = calculatorPreview(identity)
  const day = period.period_from
  const blocks = (history: HistoryDay[]) => <EconomicsBlocks preview={false} period={period}
    calculation={{...identity, ym_economics: {history}}} />
  const settings = {name: 'Настройки графика'}
  const card = render(blocks([]))

  // When
  for (const history of [[], [{day, orders_count: null}]]) {
    card.rerender(blocks(history))
    expect(screen.getByText('Нет данных истории за выбранный период.')).toBeTruthy()
    expect(screen.queryByRole('button', settings)).toBeNull()
  }
  card.rerender(blocks([{day, orders_count: 0}]))
  const button = screen.getByRole('button', settings)
  fireEvent.click(button)

  // Then
  expect(button.getAttribute('aria-expanded')).toBe('true')
  expect(screen.getByRole('group', settings).id).toBe(button.getAttribute('aria-controls'))
})
