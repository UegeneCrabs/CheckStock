import { useEffect, useRef, type ReactNode } from 'react'
export { Copy, Failure, Photo, Shimmer } from '../unit-economics/ui'

export function Modal({className, label, onClose, children, sidePanel = false}: {
  className: string; label: string; onClose: () => void; children: ReactNode; sidePanel?: boolean
}) {
  const ref = useRef<HTMLDialogElement>(null)
  const close = useRef(onClose)
  useEffect(() => {close.current = onClose}, [onClose])
  useEffect(() => {
    const dialog = ref.current
    if (!dialog) return
    const focused = document.activeElement
    if (sidePanel) dialog.show()
    else dialog.showModal()
    function escape(event: KeyboardEvent) {
      if (event.key !== 'Escape' || !sidePanel || event.defaultPrevented) return
      const nested = event.composedPath().some((element) => element instanceof HTMLDialogElement && element !== dialog)
      if (!nested && !document.querySelector('dialog:modal')) close.current()
    }
    window.addEventListener('keydown', escape)
    return () => {
      window.removeEventListener('keydown', escape)
      dialog.close()
      if (focused instanceof HTMLElement) focused.focus({preventScroll: true})
    }
  }, [sidePanel])
  return <dialog ref={ref} className={className} aria-label={label}
    onCancel={(event) => {
      if (event.target !== event.currentTarget) return
      event.preventDefault()
      event.stopPropagation()
      onClose()
    }}
    onClick={(event) => { if (event.target === event.currentTarget) onClose() }}>
    {children}
  </dialog>
}
