import { Icon } from './layout/Icon'
import { useEffect, useId, useRef, useState, type KeyboardEvent } from 'react'

type Props = {
  label: string
  options: { value: string; label: string }[]
  value: string
  onChange: (value: string) => void
}

export function SelectControl({ label, options, value, onChange }: Props) {
  const listId = useId()
  const root = useRef<HTMLDivElement>(null)
  const [active, setActive] = useState<number | null>(null)
  const selected = Math.max(0, options.findIndex(option => option.value === value))
  const open = active !== null

  useEffect(() => {
    if (!open) return
    function dismiss(event: PointerEvent) {
      if (event.target instanceof Node && !root.current?.contains(event.target)) setActive(null)
    }
    document.addEventListener('pointerdown', dismiss)
    return () => document.removeEventListener('pointerdown', dismiss)
  }, [open])

  function choose(index: number) {
    setActive(null)
    const option = options[index]
    if (option && option.value !== value) onChange(option.value)
  }

  function handleKey(event: KeyboardEvent<HTMLButtonElement>) {
    switch (event.key) {
      case 'ArrowDown':
      case 'ArrowUp': {
        const offset = event.key === 'ArrowDown' ? 1 : -1
        setActive(active === null ? selected : Math.min(options.length - 1, Math.max(0, active + offset)))
        break
      }
      case 'Home':
      case 'End':
        if (!open) return
        setActive(event.key === 'Home' ? 0 : options.length - 1)
        break
      case 'Enter':
      case ' ':
        if (active === null) setActive(selected)
        else choose(active)
        break
      case 'Escape':
        if (!open) return
        setActive(null)
        event.stopPropagation()
        break
      default:
        return
    }
    event.preventDefault()
  }

  return <div ref={root} className={open ? 'cs-wrap open' : 'cs-wrap'}>
    <button type="button" className="cs-trigger" role="combobox" aria-label={label} aria-expanded={open}
      aria-controls={open ? listId : undefined} aria-activedescendant={open ? `${listId}-${active}` : undefined}
      disabled={!options.length} onClick={() => setActive(open ? null : selected)}
      onBlur={() => setActive(null)} onKeyDown={handleKey}>
      <span className="cs-label">{options[selected]?.label}</span>
      <Icon name="expand" className="cs-chevron" size={14} />
    </button>
    {open && <div id={listId} className="cs-panel" role="listbox" aria-label={label}>
      {options.map((option, index) => <div key={option.value} id={`${listId}-${index}`} role="option"
        className={`cs-option${index === selected ? ' selected' : ''}${index === active ? ' active' : ''}`}
        aria-selected={index === selected} onMouseDown={event => event.preventDefault()} onClick={() => choose(index)}>
        {option.label}
      </div>)}
    </div>}
  </div>
}
