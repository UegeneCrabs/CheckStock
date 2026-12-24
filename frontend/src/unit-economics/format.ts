export interface Cell {
  value: number | string | null
  partial?: boolean
  title?: string
  prefix?: string
}

const number = new Intl.NumberFormat('ru-RU', {maximumFractionDigits: 2})
const money = new Intl.NumberFormat('ru-RU', {minimumFractionDigits: 2, maximumFractionDigits: 2})

export function format(value: Cell['value'] | undefined, suffix = '', precision: 'auto' | 'money' = 'auto') {
  if (value == null) return '—'
  const formatter = precision === 'money' ? money : number
  return (value !== '' && Number.isFinite(Number(value)) ? formatter.format(Number(value)) : String(value)) + suffix
}

export function isLargeAmount(text: string) {
  return /^-?(?:\d{1,3}\s)?\d{3}(?:\s\d{3}){3}/.test(text)
}

export function valueText(value: Cell['value'] | undefined, suffix?: string, formatted?: string, prefix = '') {
  const text = formatted ?? format(value, suffix)
  if (formatted && !isLargeAmount(formatted)) return prefix + formatted
  return prefix + text.replace(/[\u00a0\u202f](?=\d)/g, ' ')
}
