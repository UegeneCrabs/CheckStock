import { useCallback, useEffect } from 'react'
import { create } from 'zustand'
import { useSession } from '../auth/session'
import { ApiError, request } from './api'

interface Resource<T> {
  path: string
  data?: T
  error?: Error
  loading: boolean
}
interface State {
  resources: Record<string, Resource<unknown>>
  revision: number
}

export const useOzon = create<State>(() => ({resources: {}, revision: 0}))
const active = new Map<string, {path: string; controller: AbortController; done: Promise<void>}>()
const attached = new Map<string, {owner: symbol; path: string}>()

function save(slot: string, resource: Resource<unknown>) {
  useOzon.setState((state) => ({resources: {...state.resources, [slot]: resource}}))
}

function load(slot: string, path: string, force = false, reportVersion?: string) {
  const pending = active.get(slot)
  if (pending?.path === path) return pending.done
  const cached = useOzon.getState().resources[slot]
  if (!force && cached?.path === path && cached.data !== undefined && !cached.error) return
  pending?.controller.abort()
  const controller = new AbortController()
  const data = cached?.path === path ? cached.data : undefined
  save(slot, {path, data, loading: true})
  const done = request<unknown>(path, {signal: controller.signal, headers: reportVersion ? {'X-Ozon-Report-Version': reportVersion} : undefined}).then(
    (result) => {
      if (active.get(slot)?.controller === controller) save(slot, {path, data: result, loading: false})
    },
    (error: Error) => {
      if (active.get(slot)?.controller === controller) save(slot, {path, data, error, loading: false})
    },
  ).finally(() => {
    if (active.get(slot)?.controller === controller) active.delete(slot)
  })
  active.set(slot, {path, controller, done})
  return done
}

export function cancelResource(slot: string) {
  const pending = active.get(slot)
  active.delete(slot)
  pending?.controller.abort()
}

export async function refreshAttachedResource(slot: string, reportVersion: string) {
  const path = attached.get(slot)?.path
  if (!path) return
  cancelResource(slot)
  await load(slot, path, true, reportVersion)
  const current = useOzon.getState().resources[slot]
  if (current?.path === path && current.error) {
    if (current.error instanceof ApiError && [403, 404].includes(current.error.status)) {
      save(slot, {...current, data: undefined})
    } else throw current.error
  }
}

export function useResource<T>(slot: string, path: string | null, revision = 0, fresh = false) {
  const resource = useOzon((state) => state.resources[slot]) as Resource<T> | undefined
  const retry = useCallback(() => {
    if (!path || attached.get(slot)?.path !== path) return
    if (fresh) cancelResource(slot)
    return load(slot, path, true)
  }, [slot, path, fresh])
  useEffect(() => {
    if (!path) return
    const owner = Symbol(slot)
    attached.set(slot, {owner, path})
    void load(slot, path, fresh)
    return () => {
      queueMicrotask(() => {
        if (attached.get(slot)?.owner !== owner) return
        attached.delete(slot)
        cancelResource(slot)
      })
    }
  }, [slot, path, revision, fresh])
  const current = resource?.path === path ? resource : undefined
  return {
    data: current?.data,
    error: current?.error,
    loading: path !== null && (current?.loading ?? true),
    retry,
  }
}

export function updateResource<T>(slot: string, update: (data: T) => T) {
  const state = useOzon.getState().resources[slot] as Resource<T> | undefined
  if (state?.data !== undefined) save(slot, {...state, data: update(state.data), loading: false, error: undefined})
}

export function invalidateMetrics() {
  cancelResource('metrics')
  useOzon.setState((state) => {
    const resources = {...state.resources}
    delete resources.metrics
    return {resources, revision: state.revision + 1}
  })
}

export function resetOzon() {
  for (const slot of active.keys()) cancelResource(slot)
  attached.clear()
  useOzon.setState({resources: {}, revision: 0})
}

useSession.subscribe(({session}, {session: previous}) => {
  const user = session.status === 'authenticated' ? session.profile.id : null
  const previousUser = previous.status === 'authenticated' ? previous.profile.id : null
  if (user !== previousUser) resetOzon()
})
