export function dateLabel(date: string) {
  return /^\d{4}-\d\d-\d\d$/.test(date) ? date.split('-').reverse().join('.') : date
}

export function isoDate(date: string) {
  const input = date.trim()
  if (/^\d{4}-\d\d-\d\d$/.test(input)) return input
  return /^\d\d\.\d\d\.\d{4}$/.test(input) ? input.split('.').reverse().join('-') : ''
}
