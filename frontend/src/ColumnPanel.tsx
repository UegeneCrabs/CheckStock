import { Fragment, useId, useState } from 'react'
import { Icon } from './layout/Icon'
import './ColumnPanel.css'

type Settings = { order: string[]; hidden: string[] }

type Options = Settings & {
  labels: Record<string, string>
  details?: Record<string, Settings & { labels: Record<string, string> }>
  onDetailChange?: (key: string, settings: Settings) => void
  onChange: (settings: Settings) => void
}

type Props = Omit<Options, 'labels'> & {
  id?: string
  groups: readonly { key: string; label: string }[]
  scale?: number
  onScaleChange?: (scale: number) => void
  tableScale?: number
  onTableScaleChange?: (scale: number) => void
  calculatorScale?: number
  onCalculatorScaleChange?: (scale: number) => void
}

export function ColumnPanel({
  id: panelId, groups, scale, onScaleChange, tableScale, onTableScaleChange,
  calculatorScale, onCalculatorScaleChange, ...options
}: Props) {
  const generatedId = useId()
  const id = panelId ?? generatedId
  const [open, setOpen] = useState(false)

  return <div className="ue1c-column-settings">
    <button className="ue1c-ghost-button" type="button" aria-controls={id} aria-label="Колонки"
      title={options.details ? 'Колонки' : undefined} aria-expanded={open} onClick={() => setOpen(!open)}>
      {options.details ? <Icon name="admin" className="column-settings-icon" /> : 'Колонки'}
    </button>
    {open && <div className={options.details ? 'ue1c-column-panel has-details' : 'ue1c-column-panel'}
      id={id} role="region" aria-labelledby={id + '-title'}>
      <strong id={id + '-title'}>Порядок и видимость</strong>
      {onScaleChange && scale != null && <ScaleControl label="Масштаб шапки" value={scale} onChange={onScaleChange} />}
      {onTableScaleChange && tableScale != null && <ScaleControl label="Масштаб таблицы" value={tableScale} onChange={onTableScaleChange} />}
      {onCalculatorScaleChange && calculatorScale != null &&
        <ScaleControl label="Масштаб калькулятора" value={calculatorScale} onChange={onCalculatorScaleChange} />}
      <ColumnOptions {...options} labels={Object.fromEntries(groups.map(group => [group.key, group.label]))} />
    </div>}
  </div>
}

function ScaleControl({ label, value, onChange }: { label: string; value: number; onChange: (value: number) => void }) {
  const [draft, setDraft] = useState<string | null>(null)
  const limits = { min: 50, max: 200, step: 10 }
  function commit() {
    if (draft) {
      const rounded = Math.round(Number(draft) / limits.step) * limits.step
      onChange(Math.max(limits.min, Math.min(limits.max, rounded)))
    }
    setDraft(null)
  }
  return <div className="column-scale" role="group" aria-label={label}>
    <span>{label}</span>
    <button type="button" aria-label={'Уменьшить ' + label.toLowerCase()} disabled={value <= limits.min}
      onClick={() => onChange(value - limits.step)}>
      <Icon name="minus" className="column-icon" />
    </button>
    <label className="column-percent">
      <input type="number" aria-label={label + ' в процентах'} {...limits} value={draft ?? value}
        onChange={event => setDraft(event.target.value)} onBlur={commit}
        onKeyDown={event => {
          if (event.key === 'Enter') event.currentTarget.blur()
          if (event.key === 'Escape') setDraft(null)
        }} />%
    </label>
    <button type="button" aria-label={'Увеличить ' + label.toLowerCase()} disabled={value >= limits.max}
      onClick={() => onChange(value + limits.step)}>
      <Icon name="plus" className="column-icon" />
    </button>
  </div>
}

function ColumnOptions({ order, hidden, labels, details, onChange, onDetailChange, nested = false }: Options & { nested?: boolean }) {
  const [expanded, setExpanded] = useState<string[]>([])
  const prefix = useId()
  const first = nested ? 0 : 1

  function move(key: string, target: number) {
    const source = order.indexOf(key)
    if (source < first || target < first || target >= order.length || target === source) return
    const next = [...order]
    next.splice(source, 1)
    next.splice(target, 0, key)
    onChange({ order: next, hidden })
  }

  return order.map((key, index) => {
    if (index < first) return null
    const label = labels[key]
    const suffix = nested ? ' · ' + label : ''
    const detail = details?.[key]
    const open = expanded.includes(key)
    return <Fragment key={key}>
      <div className="ue1c-column-option" draggable
        onDragStart={event => event.dataTransfer.setData('text/plain', key)}
        onDragOver={event => event.preventDefault()}
        onDrop={event => {
          event.preventDefault()
          move(event.dataTransfer.getData('text/plain'), index)
        }}>
        <span className="ue1c-column-grip" aria-hidden="true"><Icon name="grip" className="column-icon" /></span>
        <div className="column-name">
          <input id={prefix + key} type="checkbox" aria-label={label} checked={!hidden.includes(key)} onChange={event => onChange({
            order, hidden: event.target.checked ? hidden.filter(item => item !== key) : [...hidden, key],
          })} />
          {detail ? <button className="column-disclosure" type="button" aria-label={'Показатели · ' + label} aria-expanded={open}
            onClick={() => setExpanded(open ? expanded.filter(item => item !== key) : [...expanded, key])}>
            <Icon name="chevron" className="column-icon" />{label}
          </button> : <label htmlFor={prefix + key}>{label}</label>}
        </div>
        <div className="column-actions">
          <button type="button" aria-label={'Выше' + suffix} disabled={index === first} onClick={() => move(key, index - 1)}>
            <Icon name="sortUp" className="column-icon" />
          </button>
          <button type="button" aria-label={'Ниже' + suffix} disabled={index === order.length - 1} onClick={() => move(key, index + 1)}>
            <Icon name="sortDown" className="column-icon" />
          </button>
        </div>
      </div>
      {detail && open && onDetailChange && <div className="column-details" role="group" aria-label={label}>
        <ColumnOptions {...detail} nested onChange={settings => onDetailChange(key, settings)} />
      </div>}
    </Fragment>
  })
}
