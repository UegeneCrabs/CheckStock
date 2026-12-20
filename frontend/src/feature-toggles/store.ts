import { create } from 'zustand'
import { useSession } from '../auth/session'
import { FeatureToggleHttpError, getFeatureToggles, saveFeatureToggle } from './api'
import type { FeatureToggleAssignment } from './api'

export interface FeatureToggleScope {
  readonly userId: number
}

interface FeatureToggleStore {
  scope: FeatureToggleScope | null
  values: ReadonlyMap<string, boolean>
  resolved: boolean
  synchronize: (userId: number | null) => void
  cancelRead: () => void
  refresh: () => Promise<void>
  applyAssignment: (scope: FeatureToggleScope | null, assignment: FeatureToggleAssignment) => void
  saveAssignment: (
    scope: FeatureToggleScope, key: string, userIds: readonly number[],
  ) => Promise<FeatureToggleAssignment | undefined>
  waitForAssignments: () => Promise<void>
}

export const useFeatureToggleStore = create<FeatureToggleStore>()((set, get) => {
  let reading: AbortController | undefined
  const saves = new Map<string, Promise<FeatureToggleAssignment>>()

  function cancelRead() {
    reading?.abort()
    reading = undefined
  }

  return {
    scope: null,
    values: new Map(),
    resolved: false,
    cancelRead,
    synchronize(userId) {
      if ((get().scope?.userId ?? null) === userId) return
      cancelRead()
      saves.clear()
      // Each login gets a new scope even when it uses the same account.
      set({ scope: userId === null ? null : { userId }, values: new Map(), resolved: false })
      if (userId !== null) void get().refresh()
    },
    async refresh() {
      if (!get().scope) return
      cancelRead()
      const current = new AbortController()
      reading = current
      try {
        const toggles = await getFeatureToggles(current.signal)
        if (!current.signal.aborted) {
          set({ values: new Map(toggles.map(({ key, enabled }) => [key, enabled])), resolved: true })
        }
      } catch (error) {
        if (current.signal.aborted) return
        if (error instanceof FeatureToggleHttpError && error.status === 401) {
          await useSession.getState().checkSession()
        }
        if (!current.signal.aborted) set({ values: new Map(), resolved: true })
      } finally {
        if (reading === current) reading = undefined
      }
    },
    applyAssignment(scope, assignment) {
      if (!scope || scope !== get().scope) return
      const values = new Map(get().values)
      values.set(assignment.key, assignment.enabled_user_ids.includes(scope.userId))
      set({ values })
      if (reading) void get().refresh()
    },
    async saveAssignment(scope, key, userIds) {
      if (scope !== get().scope) return
      const pending = saves.get(key)
      if (pending) return pending
      const current = saveFeatureToggle(key, userIds).then((assignment) => {
        get().applyAssignment(scope, assignment)
        return assignment
      })
      saves.set(key, current)
      try {
        return await current
      } finally {
        if (saves.get(key) === current) saves.delete(key)
      }
    },
    async waitForAssignments() {
      await Promise.allSettled(saves.values())
    },
  }
})

function synchronizeSession({ session, pending }: ReturnType<typeof useSession.getState>) {
  const userId = !pending && session.status === 'authenticated' ? session.profile.id : null
  useFeatureToggleStore.getState().synchronize(userId)
}

useSession.subscribe(synchronizeSession)
synchronizeSession(useSession.getState())
