import { useCallback, useState } from 'react'

const defaultHeight = 220

export function useHistorySize(heightOverride?: number) {
  const [size, setSize] = useState({ width: 0, height: defaultHeight })
  const ref = useCallback((svg: SVGSVGElement | null) => {
    if (!svg) return
    const measure = () => {
      const width = svg.clientWidth
      const height = svg.clientHeight
      if (width && height) {
        setSize(previous => previous.width === width && previous.height === height ? previous : { width, height })
      }
    }
    measure()
    if (typeof ResizeObserver === 'undefined') return
    const observer = new ResizeObserver(measure)
    observer.observe(svg)
    return () => observer.disconnect()
  }, [])
  return { ...size, ref, style: { height: heightOverride ?? defaultHeight } }
}
