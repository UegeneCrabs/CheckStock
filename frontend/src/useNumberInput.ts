import { useLayoutEffect, useRef, useState, type ComponentPropsWithRef, type ComponentPropsWithoutRef } from 'react'
import { format } from './unit-economics/format'

export type NumberInputProps = ComponentPropsWithoutRef<'input'> & { localized?: boolean }

function groupDigits(raw: string) {
  return raw.replace(/^-?\d+/, integer => integer.replace(/\B(?=(\d{3})+$)/g, '\u00a0'))
}

export function useNumberInput({ localized = true, value, defaultValue = '', onChange, onFocus, onBlur, onKeyDown, ...props }: NumberInputProps): ComponentPropsWithRef<'input'> {
  const [draft, setDraft] = useState(String(defaultValue))
  const [editing, setEditing] = useState(false)
  const ref = useRef<HTMLInputElement>(null)
  const caret = useRef<number | null>(null)
  const raw = String(value ?? draft).replace(/\s/g, '')
  const decimal = raw.replace(',', '.')
  const display = !localized ? raw : !editing && raw && Number.isFinite(Number(decimal)) ? format(decimal) : groupDigits(raw)

  useLayoutEffect(() => {
    if (editing) ref.current?.select()
  }, [editing])

  useLayoutEffect(() => {
    if (caret.current === null) return
    const position = caret.current
    caret.current = null
    if (editing) ref.current?.setSelectionRange(position, position)
  })

  return {
    ...props, inputMode: 'decimal', ref, value: display,
    onFocus(event) { setEditing(true); onFocus?.(event) },
    onBlur(event) { setEditing(false); onBlur?.(event) },
    onKeyDown(event) {
      onKeyDown?.(event)
      if (!localized || event.defaultPrevented) return
      const input = event.currentTarget
      const pos = input.selectionStart
      if (pos === null || pos !== input.selectionEnd) return
      // Delete the neighbouring digit instead of a separator that would immediately reappear.
      if (event.key === 'Backspace' && input.value[pos - 1] === '\u00a0') input.setSelectionRange(pos - 1, pos - 1)
      if (event.key === 'Delete' && input.value[pos] === '\u00a0') input.setSelectionRange(pos + 1, pos + 1)
    },
    onChange(event) {
      const input = event.currentTarget
      const next = input.value.replace(/\s/g, '')
      if (!/^-?\d*(?:[.,]\d*)?$/.test(next)) return
      if (localized && editing && next !== raw) {
        const digits = input.value.slice(0, input.selectionStart ?? input.value.length).replace(/\s/g, '').length
        const grouped = groupDigits(next)
        let position = 0
        for (let count = 0; count < digits; position++) {
          if (grouped[position] !== '\u00a0') count++
        }
        caret.current = position
      }
      if (next !== input.value) input.value = next
      if (value === undefined) setDraft(next)
      onChange?.(event)
    },
  }
}
