import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useLocation } from 'react-router'
import { useSession } from '../auth/session'
import { useFeatureToggleStore } from './store'
import type { FeatureToggleScope } from './store'

export function useFeatureToggle(key: string): boolean {
  return useFeatureToggleStore((state) => state.values.get(key) ?? false)
}

export function useResolvedFeatureToggle(key: string): boolean | undefined {
  return useFeatureToggleStore((state) => state.resolved ? state.values.get(key) ?? false : undefined)
}

export function useFeatureToggleRefresh() {
  const { key, pathname } = useLocation()
  const route = useMemo(() => ({ pathname }), [pathname])
  const [refreshedRoute, setRefreshedRoute] = useState<typeof route>()
  const checkSession = useSession((state) => state.checkSession)
  const cancelRead = useFeatureToggleStore((state) => state.cancelRead)
  const refresh = useFeatureToggleStore((state) => state.refresh)
  const refreshing = useRef<{ scope: FeatureToggleScope; result: Promise<void> } | null>(null)

  const confirmAndRefresh = useCallback(async () => {
    const { scope, resolved } = useFeatureToggleStore.getState()
    if (!scope) return
    if (resolved && refreshing.current?.scope !== scope) cancelRead()
    if (!(await checkSession()) || !resolved || useFeatureToggleStore.getState().scope !== scope) return
    if (refreshing.current?.scope === scope) return refreshing.current.result

    const current = { scope, result: refresh() }
    refreshing.current = current
    try {
      await current.result
    } finally {
      if (refreshing.current === current) refreshing.current = null
    }
  }, [cancelRead, checkSession, refresh])

  useEffect(() => {
    let active = true
    void confirmAndRefresh().then(() => {
      if (active) setRefreshedRoute(route)
    })
    return () => { active = false }
  }, [key, route, confirmAndRefresh])

  useEffect(() => {
    function onFocus() {
      if (document.visibilityState === 'visible') void confirmAndRefresh()
    }

    window.addEventListener('focus', onFocus)
    document.addEventListener('visibilitychange', onFocus)
    return () => {
      window.removeEventListener('focus', onFocus)
      document.removeEventListener('visibilitychange', onFocus)
    }
  }, [confirmAndRefresh])

  return refreshedRoute === route
}
