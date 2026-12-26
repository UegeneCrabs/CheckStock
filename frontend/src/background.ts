import { createContext, useContext } from 'react'

export type BackgroundSession = {
  notify: (message: string) => void
  active: Set<AbortController>
}

export const BackgroundContext = createContext<BackgroundSession | null>(null)

export function defineBackgroundProcess<T>(create: (session: BackgroundSession) => T) {
  const processes = new WeakMap<BackgroundSession, T>()
  return function useProcess() {
    const session = useContext(BackgroundContext)
    if (!session) throw new Error('BackgroundProcesses provider is missing')
    let process = processes.get(session)
    if (!process) {
      process = create(session)
      processes.set(session, process)
    }
    return process
  }
}
