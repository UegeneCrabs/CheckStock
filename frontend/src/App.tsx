import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { Navigate, Outlet, Route, Routes, useLocation } from 'react-router'
import type { SessionProfile } from './auth/api'
import { BackgroundProcesses } from './BackgroundProcesses'
import { Login } from './auth/Login'
import { useSession } from './auth/session'
import { FeatureTogglesPage } from './feature-toggles/FeatureTogglesPage'
import { useFeatureToggleRefresh, useResolvedFeatureToggle } from './feature-toggles/useFeatureToggle'
import { Header } from './layout/Header'
import { StartupError } from './layout/WarehouseError'
import { EconomicsLayout, ozonDashboardStyle } from './unit-economics/EconomicsLayout'
import { EconomicsLoading } from './unit-economics/EconomicsLoading'
import { legacyToggleUrl } from './legacy-navigation'
import {
  featureTogglesPage, homePath, loginPath, ozonAnalyzerPath, ozonEconomicsPath, pages, returnPath, yandexEconomicsPath,
} from './pages'
import type { Page } from './pages'

const OzonEconomics = lazy(() => import('./ozon/OzonEconomics'))
const YandexEconomics = lazy(() => import('./yandex-economics/YandexEconomics'))
const OzonAnalyzer = lazy(() => import('./ozon-analyzer/OzonAnalyzer').then(({ OzonAnalyzer }) => ({ default: OzonAnalyzer })))
const ozonReactToggle = 'redirect_ozon_economics_to_react'
const yandexReactToggle = 'redirect_yandex_economics_to_react'

function FeatureToggleRoute({ path, toggle, routeReady, loading, children }: {
  path: string; toggle: string; routeReady: boolean; loading: ReactNode; children: ReactNode
}) {
  const enabled = useResolvedFeatureToggle(toggle)
  const { search, hash } = useLocation()
  const redirectedTo = useRef<string | null>(null)

  useEffect(() => {
    if (!routeReady || enabled !== false) return
    const target = legacyToggleUrl(path + search + hash)
    if (redirectedTo.current === target) return
    redirectedTo.current = target
    globalThis.location.replace(target)
  }, [path, routeReady, enabled, search, hash])

  if (!routeReady || enabled !== true) return loading

  return <Suspense fallback={loading}>{children}</Suspense>
}

function SectionPage({ title, description = 'Эта страница появится в будущем' }: { title: string; description?: string }) {
  useEffect(() => {
    document.title = `РАКЕТА — ${title}`
  }, [title])

  return (
    <section className="panel ui-placeholder">
      <h1>{title}</h1>
      <p>{description}</p>
    </section>
  )
}

function Layout({ profile }: { profile: SessionProfile }) {
  const logout = useSession((state) => state.logout)
  const pending = useSession((state) => state.pending)
  const [logoutFailed, setLogoutFailed] = useState(false)

  async function handleLogout() {
    setLogoutFailed(false)
    try {
      await logout()
    } catch {
      setLogoutFailed(true)
    }
  }

  return (
    <div className="app-shell">
      <Header profile={profile} onLogout={handleLogout} pending={pending} />
      <div className="workspace">
        <main className="content">
          {logoutFailed && <p className="login-error" role="alert">Не удалось выйти. Попробуйте ещё раз.</p>}
          <BackgroundProcesses key={profile.id}><Outlet /></BackgroundProcesses>
        </main>
      </div>
    </div>
  )
}

function PageContent({ page, profile, routeReady }: {
  page: Page; profile: SessionProfile | null; routeReady: boolean
}) {
  const { pathname } = useLocation()
  if (page.path === yandexEconomicsPath && pathname === yandexEconomicsPath && profile) {
    return (
      <FeatureToggleRoute
        key={profile.id} path={page.path} toggle={yandexReactToggle}
        routeReady={routeReady} loading={<EconomicsLayout marketplace="Яндекс Маркет" className="yandex-economics" styles={[]}>
          <EconomicsLoading marketplace="yandex" userId={profile.id} />
        </EconomicsLayout>}
      >
        <YandexEconomics key={profile.id} userId={profile.id} />
      </FeatureToggleRoute>
    )
  }
  if (page.path === featureTogglesPage.path && profile) {
    return <FeatureTogglesPage userId={profile.id} />
  }
  if (page.path === ozonEconomicsPath && profile) {
    return (
      <FeatureToggleRoute
        key={page.path + profile.id} path={page.path} toggle={ozonReactToggle}
        routeReady={routeReady} loading={<EconomicsLayout marketplace="Ozon" className="ozon-economics" styles={[ozonDashboardStyle]}>
          <EconomicsLoading marketplace="ozon" userId={profile.id} />
        </EconomicsLayout>}
      >
        <OzonEconomics userId={profile.id} />
      </FeatureToggleRoute>
    )
  }
  if (page.path === ozonAnalyzerPath && profile) {
    return (
      <FeatureToggleRoute
        key={page.path + profile.id} path={page.path} toggle={ozonReactToggle}
        routeReady={routeReady} loading={<span className="ui-route-skeleton" role="status" aria-label="Загружаем анализатор Ozon" />}
      >
        <OzonAnalyzer />
      </FeatureToggleRoute>
    )
  }
  return <SectionPage title={page.label} />
}

export default function App() {
  const session = useSession((state) => state.session)
  const checkSession = useSession((state) => state.checkSession)
  const cancelCheck = useSession((state) => state.cancelCheck)
  const location = useLocation()
  const routeReady = useFeatureToggleRefresh()

  useEffect(() => {
    let active = true
    queueMicrotask(() => { if (active) void checkSession() })
    return () => {
      active = false
      cancelCheck()
    }
  }, [cancelCheck, checkSession])

  if (session.status === 'unavailable') {
    return <StartupError onRetry={() => { void checkSession() }} />
  }

  if (session.status === 'checking') {
    return (
      <main className="admin-login-shell">
        <div className="admin-login-card session-startup">
          <div className="session-startup-status" role="status">
            <span className="session-startup-spinner" aria-hidden="true" />
            <span>Загружаем РАКЕТУ…</span>
          </div>
        </div>
      </main>
    )
  }

  const target = location.pathname + location.search + location.hash
  return (
    <Routes>
      <Route path={loginPath} element={
        session.status === 'authenticated'
          ? <Navigate to={returnPath(location.state)} replace />
          : <Login />
      } />
      <Route element={
        session.status === 'authenticated'
          ? <Layout profile={session.profile} />
          : <Navigate to={loginPath} state={{ returnTo: target }} replace />
      }>
        <Route index element={<Navigate to={homePath} replace />} />
        {pages.map((page) => <Route key={page.path} path={page.path} element={
          <PageContent
            page={page}
            profile={session.status === 'authenticated' ? session.profile : null}
            routeReady={routeReady}
          />
        } />)}
        <Route path="*" element={<SectionPage title="Страница не найдена" description="Выберите раздел в меню." />} />
      </Route>
    </Routes>
  )
}
