import { create } from 'zustand'
import { AuthHttpError, createSession, fetchSession, removeSession } from './api'
import type { SessionProfile } from './api'

type ConfirmedSession =
  | { status: 'anonymous' }
  | { status: 'authenticated'; profile: SessionProfile }

type Session = ConfirmedSession | { status: 'checking' | 'unavailable' }

const deadlineMs = 30_000
const attemptMs = 6_000
const retryMs = 1_000

interface SessionStore {
  session: Session
  pending: boolean
  checkSession: () => Promise<boolean>
  cancelCheck: () => void
  login: (login: string, password: string) => Promise<void>
  logout: () => Promise<void>
}

async function confirmedSession(signal: AbortSignal): Promise<ConfirmedSession | undefined> {
  try {
    return { status: 'authenticated', profile: await fetchSession(signal) }
  } catch (error) {
    if (error instanceof AuthHttpError && error.status === 401 && error.detail === 'auth_required') {
      return { status: 'anonymous' }
    }
  }
}

async function attempt(signal: AbortSignal) {
  const controller = new AbortController()
  const abort = () => controller.abort()
  signal.addEventListener('abort', abort, { once: true })
  const timedOut = new Promise<undefined>(resolve => {
    controller.signal.addEventListener('abort', () => resolve(undefined), { once: true })
  })
  const timer = setTimeout(abort, attemptMs)
  try {
    return await Promise.race([confirmedSession(controller.signal), timedOut])
  } finally {
    clearTimeout(timer)
    signal.removeEventListener('abort', abort)
  }
}

function waitToRetry(signal: AbortSignal) {
  return new Promise<void>(resolve => {
    const timer = setTimeout(finish, retryMs)
    function finish() {
      clearTimeout(timer)
      signal.removeEventListener('abort', finish)
      resolve()
    }
    signal.addEventListener('abort', finish, { once: true })
  })
}

export const useSession = create<SessionStore>()((set, get) => {
  let check: { controller: AbortController; result: Promise<boolean> } | undefined

  function cancelCheck() {
    check?.controller.abort()
    check = undefined
  }

  async function changeSession(change: () => Promise<Session>) {
    if (get().pending) return
    cancelCheck()
    set({ pending: true })
    try {
      set({ session: await change() })
    } finally {
      set({ pending: false })
    }
  }

  async function readSession(current: AbortController, startup: boolean) {
    const { signal } = current
    const expiresAt = startup ? performance.now() + deadlineMs : Infinity
    function expire() {
      if (check?.controller !== current) return
      cancelCheck()
      set({ session: { status: 'unavailable' } })
    }
    const deadline = startup ? setTimeout(expire, deadlineMs) : undefined
    try {
      while (!signal.aborted && performance.now() < expiresAt) {
        const session = await attempt(signal)
        if (signal.aborted) return false
        if (performance.now() >= expiresAt) break
        if (session) {
          set({ session })
          return session.status === 'authenticated'
        }
        if (!startup) return false
        await waitToRetry(signal)
      }
      if (!signal.aborted) expire()
      return false
    } finally {
      clearTimeout(deadline)
      if (check?.controller === current) check = undefined
    }
  }

  return {
    session: { status: 'checking' },
    pending: false,
    cancelCheck,
    async checkSession() {
      if (check) return check.result
      if (get().pending) return false
      const { status } = get().session
      const startup = status === 'checking' || status === 'unavailable'
      if (status === 'unavailable') set({ session: { status: 'checking' } })
      const current = new AbortController()
      const result = readSession(current, startup)
      check = { controller: current, result }
      return result
    },
    login: (login, password) =>
      changeSession(async () => ({ status: 'authenticated', profile: await createSession(login, password) })),
    logout: () =>
      changeSession(async () => {
        await removeSession()
        return { status: 'anonymous' }
      }),
  }
})
