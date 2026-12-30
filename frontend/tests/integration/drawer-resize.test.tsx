import { act, fireEvent, render } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { DrawerResize } from '../../src/unit-economics/DrawerResize'

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
  localStorage.clear()
})

// allureid: 9313b626-69d8-4f71-ab9f-4cdbafcdb39a
it('две карточки независимо ограничивают ширину и снимают подписки', () => {
  // Given
  const observers = new Map<Element, () => void>()
  vi.stubGlobal('ResizeObserver', class {
    measure: () => void
    constructor(measure: () => void) { this.measure = measure }
    observe(element: Element) { observers.set(element, this.measure) }
    disconnect() {
      for (const [element, measure] of observers)
        if (measure === this.measure) observers.delete(element)
    }
  })
  const add = vi.spyOn(window, 'addEventListener')
  const remove = vi.spyOn(window, 'removeEventListener')
  function mount(key: string, initial: number) {
    localStorage.setItem(key, String(initial))
    const page = document.createElement('div')
    page.className = 'ue1c-page'
    let area = 1200
    Object.defineProperty(page, 'clientWidth', { get: () => area })
    const view = render(<DrawerResize preferenceKey={key} />, { container: page })
    const listener = add.mock.calls.findLast(([type]) => type === 'resize')![1]
    return {
      grip: view.getByRole('separator'),
      width: () => page.style.getPropertyValue('--economics-panel'),
      resize(next: number) {
        area = next
        act(() => observers.get(page)!())
      },
      close() {
        view.unmount()
        expect(page.style.getPropertyValue('--economics-panel')).toBe('')
        expect(observers.has(page)).toBe(false)
        expect(remove).toHaveBeenCalledWith('resize', listener)
      },
    }
  }
  const a = mount('A', 560)
  const b = mount('B', 620)
  const save = vi.spyOn(Storage.prototype, 'setItem')
  // When
  fireEvent.keyDown(a.grip, { key: 'ArrowLeft' })
  expect([a.width(), b.width()]).toEqual(['576px', '620px'])
  b.resize(980)
  expect(b.width()).toBe('560px')
  a.close()
  fireEvent(window, new Event('resize'))
  b.resize(1200)
  // Then
  expect(b.width()).toBe('620px')
  b.close()
  expect(observers.size).toBe(0)
  expect(save).toHaveBeenCalledTimes(1)
  expect([localStorage.getItem('A'), localStorage.getItem('B')]).toEqual(['576', '620'])
})
