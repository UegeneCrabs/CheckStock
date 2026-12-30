import { useEffect, useState, type ReactNode } from 'react'
import { BackgroundContext, type BackgroundSession } from './background'
import './background.css'

export function BackgroundProcesses({ children }: { children: ReactNode }) {
  const [notice, setNotice] = useState<{ message: string }>()
  const [session] = useState<BackgroundSession>(() => ({
    active: new Set(),
    notify: message => setNotice({ message }),
  }))

  useEffect(() => () => {
    session.active.forEach(controller => controller.abort())
    session.active.clear()
  }, [session])

  useEffect(() => {
    if (!notice) return
    const timer = setTimeout(() => setNotice(undefined), 4000)
    return () => clearTimeout(timer)
  }, [notice])

  return <BackgroundContext.Provider value={session}>
    {children}
    <div className="background-notice" aria-live="polite" aria-atomic="true">{notice?.message}</div>
  </BackgroundContext.Provider>
}
