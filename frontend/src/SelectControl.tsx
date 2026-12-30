import { Icon } from './layout/Icon'
import { useEffect, useId, useRef, useState, type KeyboardEvent } from 'react'

type Props = {
  searchable?: boolean
  label: string
  options: { value: string; label: string }[]
  value: string
  onChange: (value: string) => void
}

export function SelectControl({ label, options: items, value, onChange, searchable = false }: Props) {
  const listId = useId()
  const root = useRef<HTMLDivElement>(null)
  const [active, setActive] = useState<number | null>(null)
  const [query, setQuery] = useState('')
  const options = searchable && query ? items.filter(option =>
    option.label.toLocaleLowerCase('ru').includes(query.trim().toLocaleLowerCase('ru'))) : items
  const selected = options.findIndex(option => option.value === value)
  const initial = Math.max(0, selected)
  const open = active !== null

  function close() {
    setActive(null)
    setQuery('')
  }

  useEffect(() => {
    if (searchable && active !== null) {
      document.getElementById(listId + '-' + active)?.scrollIntoView?.({block: 'nearest'})
    }
  }, [active, listId, searchable])

  useEffect(() => {
    if (!open) return
    function dismiss(event: PointerEvent) {
      if (event.target instanceof Node && !root.current?.contains(event.target)) close()
    }
    document.addEventListener('pointerdown', dismiss)
    return () => document.removeEventListener('pointerdown', dismiss)
  }, [open])

  function choose(index: number) {
    close()
    const option = options[index]
    if (option && option.value !== value) onChange(option.value)
  }

  function handleKey(event: KeyboardEvent<HTMLButtonElement | HTMLInputElement>) {
    if (searchable && [' ', 'Home', 'End'].includes(event.key)) return
    switch (event.key) {
      case 'ArrowDown':
      case 'ArrowUp': {
        const offset = event.key === 'ArrowDown' ? 1 : -1
        setActive(active === null ? initial : Math.min(options.length - 1, Math.max(0, active + offset)))
        break
      }
      case 'Home':
      case 'End':
        if (!open) return
        setActive(event.key === 'Home' ? 0 : options.length - 1)
        break
      case 'Enter':
      case ' ':
        if (active === null) setActive(initial)
        else choose(active)
        break
      case 'Escape':
        if (!open) return
        close()
        event.stopPropagation()
        break
      default:
        return
    }
    event.preventDefault()
  }

  return <div ref={root} className={open ? 'cs-wrap open' : 'cs-wrap'}>
    {searchable ? <>
      <input role="combobox" aria-label={label} aria-autocomplete="list" aria-expanded={open} autoComplete="off"
        aria-controls={open ? listId : undefined} aria-activedescendant={open && options[active] ? listId + '-' + active : undefined}
        placeholder="Поиск категории" value={open ? query : options[selected]?.label ?? ''}
        onFocus={() => setActive(initial)} onClick={() => { if (!open) setActive(initial) }}
        onChange={event => { setQuery(event.target.value); setActive(0) }}
        onBlur={close} onKeyDown={handleKey} />
      <Icon name="expand" className="cs-chevron" size={14} />
    </> : <button type="button" className="cs-trigger" role="combobox" aria-label={label} aria-expanded={open}
      aria-controls={open ? listId : undefined} aria-activedescendant={open ? `${listId}-${active}` : undefined}
      disabled={!options.length} onClick={() => setActive(open ? null : initial)}
      onBlur={() => setActive(null)} onKeyDown={handleKey}>
      <span className="cs-label">{options[initial]?.label}</span>
      <Icon name="expand" className="cs-chevron" size={14} />
    </button>}
    {open && <div id={listId} className="cs-panel" role="listbox" aria-label={label}>
      {!options.length && <div role="status">Ничего не найдено</div>}
      {options.map((option, index) => <div key={option.value} id={`${listId}-${index}`} role="option"
        className={`cs-option${index === selected ? ' selected' : ''}${index === active ? ' active' : ''}`}
        aria-selected={index === selected} onMouseDown={event => event.preventDefault()} onClick={() => choose(index)}>
        {option.label}
      </div>)}
    </div>}
  </div>
}
