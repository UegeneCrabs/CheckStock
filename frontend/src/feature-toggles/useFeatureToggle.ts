import { useCallback, useEffect, useRef } from 'react'
import { useLocation } from 'react-router'
import { useSession } from '../auth/session'
import { useFeatureToggleStore } from './store'

export function useFeatureToggle(key: string): boolean {
  return useFeatureToggleStore((state) => state.values.get(key) ?? false)
}

export function useFeatureToggleRefresh() {
  const { key } = useLocation()
  const checkSession = useSession((state) => state.checkSession)
  const cancelRead = useFeatureToggleStore((state) => state.cancelRead)
  const refresh = useFeatureToggleStore((state) => state.refresh)
  const checking = useRef(false)

  const confirmAndRefresh = useCallback(async () => {
    if (checking.current) return
    const scope = useFeatureToggleStore.getState().scope
    checking.current = true
    cancelRead()
    try {
      await checkSession()
      if (useFeatureToggleStore.getState().scope === scope) void refresh()
    } finally {
      checking.current = false
    }
  }, [cancelRead, checkSession, refresh])

  useEffect(() => {
    if (useFeatureToggleStore.getState().scope) void confirmAndRefresh()
  }, [key, confirmAndRefresh])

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
}
