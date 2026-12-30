import { useDrawerResize } from './useDrawerResize'
import './DrawerResize.css'

export function DrawerResize({ preferenceKey }: { preferenceKey: string }) {
  const { ref, width, min, max, handlers } = useDrawerResize(preferenceKey)
  return <div ref={ref} className="ue-drawer-resize" role="separator" aria-label="Ширина карточки"
    title="Потяните, чтобы изменить ширину карточки"
    tabIndex={0} aria-orientation="vertical" aria-valuenow={width} aria-valuemin={min} aria-valuemax={max}
    {...handlers} />
}
