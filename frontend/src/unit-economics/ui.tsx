import { useState } from 'react'
import { Icon } from '../layout/Icon'
import { valueText, type Cell } from './format'
import './ui.css'

export function Value({cell, suffix, formatted}: {cell?: Cell; suffix?: string; formatted?: string}) {
  return <strong className={cell?.partial ? 'ue1c-coverage-value is-partial' : undefined}
    title={cell?.title}>
    {valueText(cell?.value, suffix, formatted, cell?.prefix)}
    {cell?.partial && cell.value != null && <small className="economics-partial" aria-label="Неполные данные"> *</small>}
  </strong>
}

export function Shimmer({label = 'Загрузка…', rows = 1}: {label?: string; rows?: number}) {
  return <span className="economics-skeleton" role="status" aria-label={label}>
    {Array.from({length: rows}, (_, index) => <i key={index} aria-hidden="true" />)}
  </span>
}

export function Failure({error, retry}: {error: Error; retry?: () => void}) {
  return <div className="economics-error" role="alert">
    <span>{error.message}</span>{retry && <button type="button" className="ue1c-ghost-button" onClick={retry}>Повторить</button>}
  </div>
}

export function Photo({src, className, name}: {src?: string | null; className: string; name?: string}) {
  const [failed, setFailed] = useState<string | null>(null)
  return <span className={className}>{src && src !== failed && /^(https?:\/\/|\/static\/)/i.test(src)
    ? <img src={src} alt="" loading="lazy" onError={() => setFailed(src)} />
    : <span aria-label="Нет фотографии">{name?.slice(0, 1).toLocaleUpperCase('ru') || '—'}</span>}</span>
}

export function Copy({text, label, className = 'ue1c-copy-value', showIcon = false}: {
  text: string; label: string; className?: string; showIcon?: boolean
}) {
  const [result, setResult] = useState('')
  function copy() {
    void navigator.clipboard?.writeText(text).then(
      () => setResult('Скопировано'),
      () => setResult('Не удалось скопировать'),
    )
  }
  return <button className={className} title={result || label} aria-label={label + ' ' + text}
    type="button" onClick={copy}>
    {showIcon ? <><strong>{text}</strong><Icon name="copy" className="copy-icon" size="1em" /></> : <>{text} ⧉</>}
  </button>
}
