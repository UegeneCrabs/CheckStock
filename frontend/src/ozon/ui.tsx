import { useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'

export function Shimmer({label = 'Загрузка…', rows = 1}: {label?: string; rows?: number}) {
  return <span className="ozon-skeleton" role="status" aria-label={label}>
    {Array.from({length: rows}, (_, index) => <i key={index} aria-hidden="true" />)}
  </span>
}

export function Failure({error, retry}: {error: Error; retry?: () => void}) {
  return <div className="ozon-error" role="alert">
    <span>{error.message}</span>{retry && <button type="button" className="ue1c-ghost-button" onClick={retry}>Повторить</button>}
  </div>
}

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
    const desktop = window.matchMedia('(min-width: 1051px)')
    function show() {
      if (!dialog) return
      if (dialog.open) dialog.close()
      if (sidePanel && desktop.matches) dialog.show()
      else dialog.showModal()
    }
    function escape(event: KeyboardEvent) {
      if (event.key !== 'Escape' || !sidePanel || !desktop.matches || event.defaultPrevented) return
      const nested = event.composedPath().some((element) => element instanceof HTMLDialogElement && element !== dialog)
      if (!nested && !document.querySelector('dialog:modal')) close.current()
    }
    show()
    desktop.addEventListener('change', show)
    window.addEventListener('keydown', escape)
    return () => {
      desktop.removeEventListener('change', show)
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

export function Photo({src, className, name}: {src?: string | null; className: string; name?: string}) {
  const [failed, setFailed] = useState<string | null>(null)
  return <span className={className}>{src && src !== failed && /^(https?:\/\/|\/static\/)/i.test(src)
    ? <img src={src} alt="" loading="lazy" onError={() => setFailed(src)} />
    : <span aria-label="Нет фотографии">{name?.slice(0, 1).toLocaleUpperCase('ru') || '—'}</span>}</span>
}

export function Copy({text, label, prefix = '', className = 'ue1c-copy-value'}: {
  text: string; label: string; prefix?: string; className?: string
}) {
  const [result, setResult] = useState('')
  function copy() {
    void navigator.clipboard?.writeText(text).then(
      () => setResult('Скопировано'),
      () => setResult('Не удалось скопировать'),
    )
  }
  return <button className={className} title={result || label} aria-label={label + ' ' + text}
    type="button" onClick={copy}>{prefix ? <>{prefix} <strong>{text}</strong></> : <>{text} ⧉</>}</button>
}
