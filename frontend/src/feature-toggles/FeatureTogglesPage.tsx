import { useEffect, useId, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { useSession } from '../auth/session'
import { canManageFeatureToggles } from './access'
import { FeatureToggleHttpError, getFeatureToggleAdmin } from './api'
import type { FeatureToggleAssignment, FeatureToggleCatalog, FeatureToggleUser } from './api'
import { useFeatureToggleStore } from './store'
import type { FeatureToggleScope } from './store'
import './feature-toggles.css'

type CatalogState =
  | { status: 'loading' | 'error' | 'denied' }
  | { status: 'ready'; catalog: FeatureToggleCatalog }

type SaveStatus = 'idle' | 'saving' | 'saved' | 'error'

interface AssignmentFormProps {
  toggle: FeatureToggleAssignment
  users: FeatureToggleUser[]
  scope: FeatureToggleScope
  handleAccessError: (error: unknown) => boolean
}

function AssignmentForm({ toggle, users, scope, handleAccessError }: AssignmentFormProps) {
  const [selected, setSelected] = useState(toggle.enabled_user_ids)
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState<SaveStatus>('idle')
  const searchId = useId()
  const searchInput = useRef<HTMLInputElement>(null)
  const saving = useRef(false)
  const selectedIds = new Set(selected)
  const selectedUsers = users.filter((user) => selectedIds.has(user.id))
  const query = search.trim().toLocaleLowerCase('ru')
  const matchingUsers = users.filter((user) =>
    `${user.full_name} (${user.login}) ID ${user.id}`.toLocaleLowerCase('ru').includes(query))

  function choose(userId: number, enabled: boolean) {
    setSelected((previous) => enabled ? [...previous, userId] : previous.filter((id) => id !== userId))
    setStatus('idle')
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (saving.current) return
    saving.current = true
    setStatus('saving')
    try {
      const assignment = await useFeatureToggleStore.getState().saveAssignment(scope, toggle.key, selected)
      if (!assignment || useFeatureToggleStore.getState().scope !== scope) return
      setSelected(assignment.enabled_user_ids)
      setStatus('saved')
    } catch (error) {
      if (!handleAccessError(error)) setStatus('error')
    } finally {
      saving.current = false
    }
  }

  return (
    <form className="feature-toggle-form" onSubmit={save}>
      <fieldset disabled={status === 'saving'}>
        <legend>{toggle.name}</legend>
        <p>{toggle.description}</p>
        <p className="feature-toggle-section">{toggle.page}</p>
        <div className="feature-toggle-picker">
          <div className="feature-toggle-picker-panel">
            <label htmlFor={searchId}>Поиск пользователей</label>
            <input
              ref={searchInput}
              id={searchId}
              type="search"
              placeholder="Имя, логин или ID"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === 'Enter' && !event.nativeEvent.isComposing) event.preventDefault()
              }}
            />
            {matchingUsers.length ? (
              <ul className="feature-toggle-users" aria-label="Результаты поиска">
                {matchingUsers.map((user) => (
                  <li key={user.id}>
                    <label className="feature-toggle-user-choice">
                      <input
                        type="checkbox"
                        checked={selectedIds.has(user.id)}
                        aria-describedby={`${searchId}-user-${user.id}`}
                        onChange={(event) => choose(user.id, event.target.checked)}
                      />
                      <span>{user.full_name} ({user.login})</span>
                    </label>
                    <UserDetails user={user} id={`${searchId}-user-${user.id}`} />
                  </li>
                ))}
              </ul>
            ) : <p className="feature-toggle-section">{query ? 'Пользователи не найдены' : 'Нет пользователей'}</p>}
          </div>
          <div className="feature-toggle-picker-panel">
            <h2>Выбрано для теста ({selectedUsers.length})</h2>
            {selectedUsers.length ? (
              <ul className="feature-toggle-users" aria-label="Выбранные пользователи">
                {selectedUsers.map((user) => (
                  <li key={user.id}>
                    <span>{user.full_name} ({user.login})</span>
                    <UserDetails user={user} />
                    <button
                      type="button"
                      className="feature-toggle-remove"
                      aria-label={`Убрать из теста ${user.full_name} (${user.login}), ID ${user.id}`}
                      onClick={(event) => {
                        const row = event.currentTarget.closest('li')
                        const adjacentRow = row?.nextElementSibling ?? row?.previousElementSibling
                        const nextControl = adjacentRow?.querySelector('button') ?? searchInput.current
                        nextControl?.focus()
                        choose(user.id, false)
                      }}
                    >Убрать</button>
                  </li>
                ))}
              </ul>
            ) : <p className="feature-toggle-section">Пользователи пока не выбраны</p>}
          </div>
        </div>
        <div className="feature-toggle-action">
          <button className="btn-primary" type="submit" disabled={status === 'saving'}>Сохранить</button>
          {status === 'saving' && <p role="status">Сохраняем…</p>}
          {status === 'saved' && <p role="status">Сохранено</p>}
          {status === 'error' && <p role="alert">Не удалось сохранить назначения.</p>}
        </div>
      </fieldset>
    </form>
  )
}

function UserDetails({ user, id }: { user: FeatureToggleUser; id?: string }) {
  return (
    <span id={id} className="feature-toggle-user-details feature-toggle-section">
      ID {user.id}{!user.is_active && ' · Неактивен'}
    </span>
  )
}

function Catalog({ scope }: { scope: FeatureToggleScope }) {
  const [state, setState] = useState<CatalogState>({ status: 'loading' })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const request = new AbortController()
    async function load() {
      await useFeatureToggleStore.getState().waitForAssignments()
      if (request.signal.aborted) return
      try {
        const catalog = await getFeatureToggleAdmin(request.signal)
        if (!request.signal.aborted) setState({ status: 'ready', catalog })
      } catch (error) {
        if (!request.signal.aborted && !hideOnAccessError(error, scope, setState)) setState({ status: 'error' })
      }
    }
    void load()
    return () => request.abort()
  }, [scope, attempt])

  if (state.status === 'ready') {
    if (state.catalog.toggles.length === 0) return <p>Пока нет зарегистрированных флагов.</p>
    return state.catalog.toggles.map((toggle) => (
      <AssignmentForm
        key={toggle.key}
        toggle={toggle}
        users={state.catalog.users}
        scope={scope}
        handleAccessError={(error) => hideOnAccessError(error, scope, setState)}
      />
    ))
  }
  if (state.status === 'denied') return <p role="alert">Нет доступа</p>
  if (state.status === 'error') {
    return (
      <>
        <p role="alert">Не удалось загрузить фичи.</p>
        <button className="btn-primary" type="button" onClick={() => {
          setState({ status: 'loading' })
          setAttempt((previous) => previous + 1)
        }}>Повторить</button>
      </>
    )
  }
  return <p role="status">Загружаем фичи…</p>
}

function hideOnAccessError(
  error: unknown,
  scope: FeatureToggleScope,
  setState: (state: CatalogState) => void,
): boolean {
  if (!(error instanceof FeatureToggleHttpError) || (error.status !== 401 && error.status !== 403)) return false
  if (useFeatureToggleStore.getState().scope === scope) {
    setState({ status: 'denied' })
    if (error.status === 401) void useSession.getState().checkSession()
  }
  return true
}

export function FeatureTogglesPage({ userId }: { userId: number }) {
  const scope = useFeatureToggleStore((state) => state.scope)
  useEffect(() => {
    document.title = 'РАКЕТА — Управление фичами'
  }, [])

  function content() {
    if (!canManageFeatureToggles(userId)) return <p role="alert">Нет доступа</p>
    if (scope?.userId !== userId) return <p role="status">Загружаем фичи…</p>
    return <Catalog scope={scope} />
  }

  return (
    <section className="panel feature-toggle-page">
      <h1>Управление фичами</h1>
      {content()}
    </section>
  )
}
