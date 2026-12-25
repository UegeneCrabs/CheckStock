import { legacyPageUrl } from './legacy-navigation'

export function reactDataUrl(path: string) {
  return legacyPageUrl('/static/checkstock-ui' + path).href
}

export function fetchApi(url: string, options?: RequestInit) {
  const headers = new Headers(options?.headers)
  headers.set('Accept', 'application/json')
  if (options?.body && !headers.has('Content-Type')) headers.set('Content-Type', 'application/json')
  return fetch(url, {
    ...options,
    headers,
    credentials: 'include',
    cache: 'no-store',
    redirect: 'error',
  })
}
