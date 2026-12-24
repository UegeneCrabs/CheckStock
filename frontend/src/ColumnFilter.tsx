import { useId, useLayoutEffect, useRef, useState } from 'react'
import { Icon } from './layout/Icon'
import './ColumnFilter.css'

declare global {
  interface Window {
    OzonTableLayout: {
      anchorFilter(button: HTMLButtonElement, menu: HTMLElement, close: () => void): () => void
    }
  }
}

interface Props {
  label: string
  numeric?: boolean
  direction?: number
  resetSort?: boolean
  values: string[] | (() => string[])
  selection: ReadonlySet<string> | null
  disabled: boolean
  onApply: (selection: ReadonlySet<string> | null) => void
  onSort: (direction: number) => void
}

const display = (value: string) => value || '(пусто)'

export function ColumnFilter(props: Props) {
  const name = 'Фильтр · ' + props.label
  const id = useId()
  const trigger = useRef<HTMLButtonElement>(null)
  const popover = useRef<HTMLDivElement>(null)
  const [open, setOpen] = useState(false)

  useLayoutEffect(() => {
    const menu = popover.current
    if (open && trigger.current && menu) {
      return window.OzonTableLayout.anchorFilter(trigger.current, menu, () => menu.hidePopover())
    }
  }, [open])

  function close() {
    popover.current?.hidePopover()
    trigger.current?.focus()
  }

  return <>
    <button type="button" className={'tf-btn' + (props.selection ? ' tf-btn--active' : '') + (open ? ' tf-btn--menu-open' : '')}
      title={name} aria-label={name} aria-expanded={open} popoverTarget={id} disabled={props.disabled} ref={trigger}>
      <Icon name="filter" className="column-icon" />
    </button>
    <div id={id} ref={popover} popover="auto" className="tf-popover open column-filter" role="dialog" aria-label={name}
      onToggle={event => setOpen(event.currentTarget.matches(':popover-open'))}>
      {open && <FilterContent {...props} close={close} />}
    </div>
  </>
}

function FilterContent({ resetSort = true, label, numeric, direction, values: choices, selection, onApply, onSort, close }: Props & { close: () => void }) {
  const [values] = useState(choices)
  const [draft, setDraft] = useState(() => new Set(selection ? values.filter(value => selection.has(value)) : values))
  const [query, setQuery] = useState('')
  const normalize = (value: string) => numeric ? value.replace(/\s/g, '').replace(',', '.') : value.toLocaleLowerCase('ru')
  const search = normalize(query.trim())
  const shown = search ? values.filter(value => normalize(display(value)).includes(search)) : values

  function sort(next: number) {
    onSort(next)
    close()
  }

  return <>
    <div className="tf-sort">
      <button type="button" className="tf-sort-btn" aria-pressed={direction === 1} onClick={() => sort(1)}>
        {numeric ? 'По возрастанию' : 'Сортировать А → Я'}
      </button>
      <button type="button" className="tf-sort-btn" aria-pressed={direction === -1} onClick={() => sort(-1)}>
        {numeric ? 'По убыванию' : 'Сортировать Я → А'}
      </button>
      {resetSort && !!direction && <button type="button" className="tf-sort-btn" onClick={() => sort(0)}>Сбросить сортировку</button>}
    </div>
    <div className="tf-divider" />
    <div className="tf-quick-row">
      <button type="button" className="tf-link" onClick={() => setDraft(new Set(values))}>Выбрать все ({values.length})</button>
      <button type="button" className="tf-link" onClick={() => setDraft(new Set())}>Сбросить</button>
      <span className="tf-shown">Показано: {draft.size}</span>
    </div>
    <div className="tf-search-wrap">
      <input type="search" className="tf-search-input" placeholder="Поиск"
        aria-label={label === 'Комментарии' ? 'Поиск по комментариям' : 'Поиск · ' + label}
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
  </>
}
