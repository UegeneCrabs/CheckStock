import { lazy, Suspense, useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import { Navigate, Outlet, Route, Routes, useLocation } from 'react-router'
import type { SessionProfile } from './auth/api'
import { Login } from './auth/Login'
import { useSession } from './auth/session'
import { FeatureTogglesPage } from './feature-toggles/FeatureTogglesPage'
import { useFeatureToggleRefresh, useResolvedFeatureToggle } from './feature-toggles/useFeatureToggle'
import { Header } from './layout/Header'
import { legacyOzonUrl } from './legacy-navigation'
import { featureTogglesPage, homePath, loginPath, ozonAnalyzerPath, ozonEconomicsPath, pages, returnPath } from './pages'
import type { Page } from './pages'

const OzonEconomics = lazy(() => import('./ozon/OzonEconomics'))
const OzonAnalyzer = lazy(() => import('./ozon-analyzer/OzonAnalyzer').then(({ OzonAnalyzer }) => ({ default: OzonAnalyzer })))
const ozonReactToggle = 'redirect_ozon_economics_to_react'

function OzonSwitch({ path, routeReady, loadingLabel, children }: {
  path: string; routeReady: boolean; loadingLabel: string; children: ReactNode
}) {
  const enabled = useResolvedFeatureToggle(ozonReactToggle)
  const { search, hash } = useLocation()

  useEffect(() => {
    if (!routeReady || enabled !== false) return
    globalThis.location.replace(legacyOzonUrl(path + search + hash))
  }, [path, routeReady, enabled, search, hash])

  const loading = <span className="ui-route-skeleton" role="status" aria-label={loadingLabel} />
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
          <Outlet />
        </main>
      </div>
    </div>
  )
}

function PageContent({ page, profile, routeReady }: {
  page: Page; profile: SessionProfile | null; routeReady: boolean
}) {
  if (page.path === featureTogglesPage.path && profile) {
    return <FeatureTogglesPage userId={profile.id} />
  }
  if (page.path === ozonEconomicsPath && profile) {
    return (
      <OzonSwitch key={page.path + profile.id} path={page.path} routeReady={routeReady} loadingLabel="Загружаем юнит-экономику Ozon">
        <OzonEconomics userId={profile.id} />
      </OzonSwitch>
    )
  }
  if (page.path === ozonAnalyzerPath && profile) {
    return (
      <OzonSwitch key={page.path + profile.id} path={page.path} routeReady={routeReady} loadingLabel="Загружаем анализатор Ozon">
        <OzonAnalyzer />
      </OzonSwitch>
    )
  }
  return <SectionPage title={page.label} />
}

export default function App() {
  const session = useSession((state) => state.session)
  const checkSession = useSession((state) => state.checkSession)
  const location = useLocation()
  const routeReady = useFeatureToggleRefresh()

  useEffect(() => {
    void checkSession()
  }, [checkSession])

  if (session.status === 'checking' || session.status === 'unavailable') {
    const checking = session.status === 'checking'
    return (
      <main className="admin-login-shell">
        <div className="admin-login-card">
          <p role={checking ? 'status' : 'alert'}>
            {checking ? 'Проверяем сессию…' : 'Не удалось проверить сессию.'}
          </p>
          {!checking && <button className="btn-primary" type="button" onClick={checkSession}>Повторить</button>}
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
          <PageContent page={page} profile={session.status === 'authenticated' ? session.profile : null} routeReady={routeReady} />
        } />)}
        <Route path="*" element={<SectionPage title="Страница не найдена" description="Выберите раздел в меню." />} />
      </Route>
    </Routes>
  )
}
