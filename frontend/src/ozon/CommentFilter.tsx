import { useEffect, useId, useRef, useState } from 'react'

interface Props {
  values: string[]
  selection: ReadonlySet<string> | null
  disabled: boolean
  onApply: (selection: ReadonlySet<string> | null) => void
  onSort: (direction: number) => void
}

const label = 'Фильтр · Комментарии'
const display = (value: string) => value || '(пусто)'

export function CommentFilter({values, selection, disabled, onApply, onSort}: Props) {
  const id = useId()
  const trigger = useRef<HTMLButtonElement>(null)
  const popover = useRef<HTMLDivElement>(null)
  const [open, setOpen] = useState(false)
  const [draft, setDraft] = useState<ReadonlySet<string>>(new Set())
  const [query, setQuery] = useState('')
  const search = query.trim().toLocaleLowerCase('ru')
  const shown = values.filter((value) => display(value).toLocaleLowerCase('ru').includes(search))

  useEffect(() => {
    if (!open) return
    function hideOnScroll(event: Event) {
      const menu = popover.current
      if (menu?.matches(':popover-open') && !(event.target instanceof Node && menu.contains(event.target))) {
        menu.hidePopover()
      }
    }
    window.addEventListener('scroll', hideOnScroll, true)
    return () => window.removeEventListener('scroll', hideOnScroll, true)
  }, [open])

  function position(menu: HTMLDivElement, button: HTMLButtonElement) {
    const anchor = button.getBoundingClientRect()
    const {width, height} = menu.getBoundingClientRect()
    menu.style.left = Math.max(8, Math.min(anchor.left, window.innerWidth - width - 8)) + 'px'
    menu.style.top = (anchor.bottom + height + 14 > window.innerHeight
      ? Math.max(8, anchor.top - height - 6) : anchor.bottom + 6) + 'px'
  }

  function close() {
    popover.current?.hidePopover()
    trigger.current?.focus()
  }

  function sort(direction: number) {
    onSort(direction)
    close()
  }

  return <>
    <button type="button" className={'tf-btn' + (selection ? ' tf-btn--active' : '') + (open ? ' tf-btn--menu-open' : '')}
      title={label} aria-label={label} aria-expanded={open} popoverTarget={id} disabled={disabled} ref={trigger}
      onClick={() => {
        if (open) return
        setQuery('')
        setDraft(selection ? new Set(values.filter((value) => selection.has(value))) : new Set(values))
      }}>
      <svg width="12" height="12" viewBox="0 0 16 16" fill="none" aria-hidden="true">
        <path d="M2 3h12l-4.6 5.4v4L7.6 14v-5.6z" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    </button>
    <div id={id} ref={popover} popover="auto" className="tf-popover open ozon-comment-filter" role="dialog" aria-label={label}
      onToggle={(event) => {
        const isOpen = event.currentTarget.matches(':popover-open')
        setOpen(isOpen)
        if (isOpen && trigger.current) position(event.currentTarget, trigger.current)
      }}>
      <div className="tf-sort">
        <button type="button" className="tf-sort-btn" onClick={() => sort(1)}>Сортировать А → Я</button>
        <button type="button" className="tf-sort-btn" onClick={() => sort(-1)}>Сортировать Я → А</button>
      </div>
      <div className="tf-divider" />
      <div className="tf-quick-row">
        <button type="button" className="tf-link" onClick={() => setDraft(new Set(values))}>Выбрать все ({values.length})</button>
        <button type="button" className="tf-link" onClick={() => setDraft(new Set())}>Сбросить</button>
        <span className="tf-shown">Показано: {draft.size}</span>
      </div>
      <div className="tf-search-wrap">
        <input type="search" className="tf-search-input" placeholder="Поиск" aria-label="Поиск по комментариям"
          value={query} onChange={(event) => setQuery(event.target.value)} />
      </div>
      <div className="tf-values">{shown.length
        ? shown.map((value) => <label className="tf-value-item" key={value}>
          <input type="checkbox" checked={draft.has(value)} onChange={(event) => {
            const next = new Set(draft)
            if (event.target.checked) next.add(value)
            else next.delete(value)
            setDraft(next)
          }} />
          <span title={display(value)}>{display(value)}</span>
        </label>)
        : <div className="tf-values-empty">Нет значений</div>}
      </div>
      <div className="tf-actions">
        <button type="button" className="tf-btn-cancel" onClick={close}>Отмена</button>
        <button type="button" className="tf-btn-ok" onClick={() => {
          onApply(values.every((value) => draft.has(value)) ? null : draft)
          close()
        }}>OK</button>
      </div>
    </div>
  </>
}
