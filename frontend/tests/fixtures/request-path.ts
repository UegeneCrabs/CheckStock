export function requestPath(input: string) {
  const { pathname, search } = new URL(input, 'http://localhost:8000')
  return pathname + search
}
