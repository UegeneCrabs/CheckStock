import { dateLabel, isoDate } from '../dates'

export const presets = ['7', '14', '30']

function validDate(value: string) {
  const iso = isoDate(value)
  const time = Date.parse(iso)
  return Number.isFinite(time) && !iso.startsWith('0000') && new Date(time).toISOString().startsWith(iso)
}

export function validate(start: string, end: string, last?: string) {
  if (!start) return 'Укажите начало периода.'
  if (!end) return 'Укажите конец периода.'
  if (!validDate(start) || !validDate(end)) return 'Проверьте даты. Используйте формат дд.мм.гггг.'
  const days = (Date.parse(isoDate(end)) - Date.parse(isoDate(start))) / 86400000 + 1
  if (days < 1) return 'Начало периода не может быть позже конца.'
  if (days > 366) return 'Максимальный период — 366 дней.'
  if (last && isoDate(end) > last) return 'Выберите конец периода не позже ' + dateLabel(last) + '.'
}
