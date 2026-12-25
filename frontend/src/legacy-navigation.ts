export function legacyPageUrl(path: string) {
  const origin = import.meta.env.VITE_CHECKSTOCK_LEGACY_ORIGIN
    || (import.meta.env.DEV ? 'http://localhost:8000' : 'https://rocketbm.ru')
  return new URL(path, origin)
}

export function legacyToggleUrl(path: string) {
  const target = legacyPageUrl(path)
  target.searchParams.set('ui', 'legacy')
  return target.href
}
