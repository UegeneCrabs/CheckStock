import { useId, useRef, useState, type ClipboardEvent } from 'react'
import { dateLabel, isoDate } from './dates'
import '../../static/common/report-date.css'
import './DateField.css'

type Props = {
  label: string
  shortLabel: string
  value: string
  onChange: (value: string) => void
}

const digitsOnly = 'Введите дату цифрами.'

function format(raw: string) {
  let day: string, month: string, year: string
  if (/^\d{0,8}$/.test(raw)) {
    day = raw.slice(0, 2)
    month = raw.slice(2, 4)
    year = raw.slice(4)
  } else if (/^\d{0,2}\.\d{0,2}(?:\.\d{0,4})?$/.test(raw)) {
    [day, month, year = ''] = raw.split('.')
  } else return { error: digitsOnly }

  if (day.length === 2 && (Number(day) < 1 || Number(day) > 31)) {
    return { error: 'День должен быть от 01 до 31.' }
  }
  if (month.length === 2 && (Number(month) < 1 || Number(month) > 12)) {
    return { error: 'Месяц должен быть от 01 до 12.' }
  }
  const firstDot = day.length === 2 || month || year ? '.' : ''
  const secondDot = month.length === 2 || year ? '.' : ''
  return { text: `${day}${firstDot}${month}${secondDot}${year}` }
}

function formattedCaret(raw: string, caret: number, text: string) {
  let digits = raw.slice(0, caret).replaceAll('.', '').length
  let separators = caret - digits
  let position = 0
  while (position < text.length && (digits > 0 || (text[position] === '.' && separators > 0))) {
    if (text[position] === '.') separators--
    else digits--
    position++
  }
  if (text[position] === '.' && raw[caret] !== '.') position++
  return position
}

export function DateField({ label, shortLabel, value, onChange }: Props) {
  const picker = useRef<HTMLInputElement>(null)
  const hintId = useId()
  const [hint, setHint] = useState('')

  function edit(input: HTMLInputElement, raw: string, caret: number, previousCaret: number) {
    const result = format(raw)
    if (result.text === undefined) {
      input.value = value
      input.setSelectionRange(previousCaret, previousCaret)
      setHint(result.error)
      return
    }
    input.value = result.text
    const nextCaret = formattedCaret(raw, caret, result.text)
    input.setSelectionRange(nextCaret, nextCaret)
    setHint('')
    if (result.text !== value) onChange(result.text)
  }

  function paste(event: ClipboardEvent<HTMLInputElement>) {
    event.preventDefault()
    const inserted = event.clipboardData.getData('text')
    if (!/^(?:\d{1,8}|\d{2}\.\d{2}\.\d{4})$/.test(inserted)) {
      setHint(digitsOnly)
      return
    }
    const input = event.currentTarget
    const start = input.selectionStart ?? value.length
    const end = input.selectionEnd ?? start
    edit(input, value.slice(0, start) + inserted + value.slice(end), start + inserted.length, start)
  }

  return <label>
    <span aria-hidden="true">{shortLabel}</span>
    <span className="report-date">
      <input type="text" inputMode="numeric" placeholder="дд.мм.гггг" aria-label={label}
        aria-describedby={hint ? hintId : undefined} value={value} onBlur={() => setHint('')} onPaste={paste}
        onChange={event => {
          const input = event.currentTarget
          const { inputType, data } = event.nativeEvent as InputEvent
          const raw = input.value
          const caret = input.selectionStart ?? raw.length
          if (data === '.') {
            input.value = value
            input.setSelectionRange(caret - 1, caret - 1)
            return
          }
          if (value[caret] === '.' && raw === value.slice(0, caret) + value.slice(caret + 1)) {
            // Removing a separator edits the adjacent digit while preserving the other date parts.
            if (inputType === 'deleteContentBackward' && /\d/.test(value.charAt(caret - 1))) {
              edit(input, value.slice(0, caret - 1) + value.slice(caret), caret - 1, caret)
              return
            }
            if (inputType === 'deleteContentForward' && /\d/.test(value.charAt(caret + 1))) {
              edit(input, value.slice(0, caret + 1) + value.slice(caret + 2), caret + 1, caret)
              return
            }
            input.value = value
            input.setSelectionRange(caret, caret)
            return
          }
          edit(input, raw, caret, Math.max(0, caret - (data?.length ?? 0)))
        }} />
      <input ref={picker} type="date" tabIndex={-1} aria-hidden="true" value={isoDate(value)} onChange={event => {
        setHint('')
        onChange(dateLabel(event.target.value))
      }} />
      <button type="button" aria-label={`Открыть календарь: ${label}`} onClick={() => picker.current?.showPicker?.()} />
      {hint && <span id={hintId} className="date-field-hint" role="status">{hint}</span>}
    </span>
  </label>
}
