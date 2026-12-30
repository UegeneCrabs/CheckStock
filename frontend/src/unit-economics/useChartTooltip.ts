import { useId, useLayoutEffect, useRef, useState } from 'react'

export function useChartTooltip(dayCount: number) {
  const [day, setDay] = useState<number | null>(null)
  const tipId = useId()
  const guide = useRef<SVGLineElement>(null)
  const tip = useRef<HTMLDivElement>(null)
  const timer = useRef<number | undefined>(undefined)
  const active = day !== null && day < dayCount

  function select(index: number | null) {
    window.clearTimeout(timer.current)
    setDay(index)
  }
  function leave() {
    window.clearTimeout(timer.current)
    timer.current = window.setTimeout(() => setDay(null), 160)
  }

  useLayoutEffect(() => {
    const marker = guide.current
    const graph = marker?.ownerSVGElement
    const node = tip.current
    if (!node || !graph || !marker) return
    const place = () => {
      const area = graph.getBoundingClientRect()
      const pane = graph.closest('.ue1c-drawer-body')?.getBoundingClientRect()
      if (pane?.height && (area.bottom <= pane.top || area.top >= pane.bottom || !area.width)) {
        select(null)
        return
      }
      const anchor = marker.getBoundingClientRect().left
      const gap = 8
      const right = Math.min(window.innerWidth - gap, area.right)
      const left = Math.max(gap, area.left)
      const bottom = window.innerHeight - gap
      const above = area.top - gap * 2
      const below = bottom - area.bottom - gap
      node.style.width = Math.min(360, Math.max(0, right - left)) + 'px'
      const onTop = node.scrollHeight <= above || above >= below
      node.style.maxHeight = Math.min(bottom - gap, Math.max(96, onTop ? above : below)) + 'px'
      const preferred = anchor + gap + node.offsetWidth <= right ? anchor + gap : anchor - gap - node.offsetWidth
      node.style.left = Math.max(left, Math.min(preferred, right - node.offsetWidth)) + 'px'
      const top = onTop ? area.top - gap - node.offsetHeight : area.bottom + gap
      node.style.top = Math.max(gap, Math.min(top, bottom - node.offsetHeight)) + 'px'
    }
    const dismiss = (event: Event) => {
      if (event.target instanceof Node && !node.contains(event.target) && !graph.contains(event.target)) select(null)
    }
    const escape = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return
      event.preventDefault()
      event.stopPropagation()
      select(null)
    }
    place()
    document.addEventListener('keydown', escape, true)
    document.addEventListener('pointerdown', dismiss, true)
    document.addEventListener('scroll', place, true)
    window.addEventListener('resize', place)
    return () => {
      window.clearTimeout(timer.current)
      document.removeEventListener('keydown', escape, true)
      document.removeEventListener('pointerdown', dismiss, true)
      document.removeEventListener('scroll', place, true)
      window.removeEventListener('resize', place)
    }
  }, [day, active])

  function keepOpen() {
    window.clearTimeout(timer.current)
  }

  return { day: active ? day : null, tipId, guide, tip, select, leave, keepOpen }
}
