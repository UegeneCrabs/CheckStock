import { useLayoutEffect, useRef, useState } from 'react'
import type { KeyboardEvent, PointerEvent } from 'react'
import { readPreference, savePreference } from '../preferences'

function initialWidth(key: string) {
  const saved = readPreference<number | null>(key, null)
  return saved && Number.isSafeInteger(saved) && saved > 0 ? saved : null
}

type Gesture = { id: number; x: number; width: number }

export function useDrawerResize(key: string) {
  const grip = useRef<HTMLDivElement>(null)
  const page = useRef<HTMLElement | null>(null)
  const gesture = useRef<Gesture | null>(null)
  const [preferred, setPreferred] = useState(() => initialWidth(key))
  const [preview, setPreview] = useState<number>()
  const [bounds, setBounds] = useState({ area: 0, viewport: window.innerWidth })
  const max = Math.max(0, bounds.area - 420)
  const min = Math.min(360, max)
  const clamp = (value: number) => Math.min(max, Math.max(min, value))
  const defaultWidth = Math.min(550, Math.max(520, bounds.viewport * 0.39))
  const width = clamp(preview ?? preferred ?? defaultWidth)

  useLayoutEffect(() => {
    const element = grip.current!
    const container = element.closest<HTMLElement>('.ue1c-page')
    if (!container) return
    page.current = container
    const measure = () => {
      setBounds({ area: container.clientWidth, viewport: window.innerWidth })
      if (window.innerWidth <= 1050 && gesture.current) {
        if (element.hasPointerCapture(gesture.current.id)) element.releasePointerCapture(gesture.current.id)
        gesture.current = null
        setPreview(undefined)
      }
    }
    measure()
    const observer = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(measure)
    observer?.observe(container, { box: 'border-box' })
    window.addEventListener('resize', measure)
    return () => {
      observer?.disconnect()
      window.removeEventListener('resize', measure)
      container.style.removeProperty('--economics-panel')
    }
  }, [])

  useLayoutEffect(() => {
    page.current?.style.setProperty('--economics-panel', width + 'px')
  }, [width])

  function commit(value: number) {
    const next = Math.round(clamp(value))
    if (next <= 0) return
    setPreferred(next)
    savePreference(key, next)
  }

  function finish(event: PointerEvent<HTMLDivElement>, save: boolean) {
    const start = gesture.current
    if (!start || start.id !== event.pointerId) return
    gesture.current = null
    if (save && event.clientX !== start.x) commit(start.width + start.x - event.clientX)
    setPreview(undefined)
    if (event.currentTarget.hasPointerCapture(start.id)) event.currentTarget.releasePointerCapture(start.id)
  }

  const handlers = {
    onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
      if (gesture.current) return
      switch (event.key) {
        case 'ArrowLeft': commit(width + 16); break
        case 'ArrowRight': commit(width - 16); break
        case 'Home': commit(min); break
        case 'End': commit(max); break
        default: return
      }
      event.preventDefault()
    },
    onPointerDown(event: PointerEvent<HTMLDivElement>) {
      if (event.button !== 0 || !event.isPrimary || gesture.current) return
      event.preventDefault()
      event.currentTarget.setPointerCapture(event.pointerId)
      gesture.current = { id: event.pointerId, x: event.clientX, width }
    },
    onPointerMove(event: PointerEvent<HTMLDivElement>) {
      const start = gesture.current
      if (start?.id === event.pointerId) setPreview(start.width + start.x - event.clientX)
    },
    onPointerUp: (event: PointerEvent<HTMLDivElement>) => finish(event, true),
    onPointerCancel: (event: PointerEvent<HTMLDivElement>) => finish(event, false),
    onLostPointerCapture: (event: PointerEvent<HTMLDivElement>) => finish(event, false),
  }

  return { ref: grip, width, min, max, handlers }
}
