import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { RefObject } from 'react'
import { NavLink, useLocation } from 'react-router'
import type { SessionProfile } from '../auth/api'
import { canManageFeatureToggles } from '../feature-toggles/access'
import { legacyPageUrl } from '../legacy-navigation'
import { adminPage, featureTogglesPage, integrationsPage, isPageActive, pages, profilePage } from '../pages'
import type { Marketplace } from '../pages'
import { Icon } from './Icon'
import { Navigation } from './Navigation'

const marketplaceNames: Record<Marketplace, string> = {
  wb: 'Wildberries',
  ozon: 'Ozon',
  ym: 'Яндекс Маркет',
}

interface HeaderProps {
  profile: SessionProfile
  onLogout: () => Promise<void>
  pending: boolean
}

const mobileQuery = '(max-width: 800px)'

function FullscreenButton({ onSuccess }: { onSuccess: () => void }) {
  const [fullscreen, setFullscreen] = useState(() => Boolean(document.fullscreenElement))
  const [pending, setPending] = useState(false)
  const [failed, setFailed] = useState(false)
  const label = fullscreen ? 'Выйти из полноэкранного режима' : 'На весь экран'

  useEffect(() => {
    const sync = () => setFullscreen(Boolean(document.fullscreenElement))
    document.addEventListener('fullscreenchange', sync)
    return () => document.removeEventListener('fullscreenchange', sync)
  }, [])

  useEffect(() => {
    if (!failed) return
    const timeout = window.setTimeout(() => setFailed(false), 4000)
    return () => window.clearTimeout(timeout)
  }, [failed])

  async function toggle() {
    setFailed(false)
    setPending(true)
    try {
      if (document.fullscreenElement) await document.exitFullscreen()
      else await document.documentElement.requestFullscreen()
      onSuccess()
    } catch {
      setFailed(true)
    } finally {
      setPending(false)
    }
  }

  return (
    <>
      <button className="bar-action" type="button" onClick={toggle} disabled={pending} aria-label={label} title={label}>
        <Icon name={fullscreen ? 'restore' : 'fullscreen'} /><span>{label}</span>
      </button>
      {failed && <div className="bar-fullscreen-error" role="alert">Не удалось переключить полноэкранный режим</div>}
    </>
  )
}

function RocketMark({ rocketRef }: { rocketRef: RefObject<SVGSVGElement | null> }) {
  const [flight, setFlight] = useState(0)

  return (
    <button type="button" className="bar-action" aria-label="Запустить ракету"
      onClick={() => setFlight(value => value + 1)}>
      <span className="brand-mark" aria-hidden="true">
        <svg ref={rocketRef} key={flight} className={flight ? 'rocket-flight' : undefined}
          width="26" height="26" viewBox="0 0 32 32">
          <g transform="rotate(45 16 16)">
            <path fill="#ffca55" d="M13 24q3 13 6 0Z" />
            <path fill="#c7d9ff" d="M11 14Q5 17 6 25l6-4h8l6 4q1-8-5-11Z" />
            <path fill="white" d="M16 1Q7 9 12 23h8Q25 9 16 1Z" />
            <circle cx="16" cy="12" r="3" fill="#4665ef" />
          </g>
        </svg>
      </span>
    </button>
  )
}

export function Header(props: HeaderProps) {
  const { pathname } = useLocation()
  // AppBar перемонтируется при навигации и смене ширины, Header живёт всю сессию страницы.
  const rocketRef = useRef<SVGSVGElement>(null)
  useLayoutEffect(() => {
    rocketRef.current?.classList.add('rocket-flight')
  }, [])
  const [mobile, setMobile] = useState(() => window.matchMedia(mobileQuery).matches)

  useEffect(() => {
    const query = window.matchMedia(mobileQuery)
    const resize = () => setMobile(query.matches)
    query.addEventListener('change', resize)
    resize()
    return () => query.removeEventListener('change', resize)
  }, [])

  return <AppBar key={pathname + mobile} rocketRef={rocketRef} {...props} mobile={mobile} pathname={pathname} />
}

function AppBar({ profile, onLogout, pending, mobile, pathname, rocketRef }: HeaderProps & {
  mobile: boolean; pathname: string; rocketRef: RefObject<SVGSVGElement | null>
}) {
  const [compact, setCompact] = useState(false)
  const header = useRef<HTMLElement>(null)
  const [expanded, setExpanded] = useState(false)
  const menu = useRef<HTMLButtonElement>(null)
  const panel = useRef<HTMLDivElement>(null)

  useLayoutEffect(() => {
    const bar = header.current
    if (mobile || !bar || typeof ResizeObserver === 'undefined') return
    const tools = bar.querySelector<HTMLElement>('.bar-tools')!
    const brand = bar.querySelector<HTMLElement>('.bar-brand')!

    function measure() {
      if (!bar) return
      // Измеряем полный ряд до отрисовки, даже если сейчас видны только иконки.
      bar.removeAttribute('data-compact')
      const padding = parseFloat(getComputedStyle(bar).paddingRight)
      const collapsed = tools.getBoundingClientRect().right > bar.getBoundingClientRect().right - padding + 0.5
      bar.toggleAttribute('data-compact', collapsed)
      setCompact(collapsed)
    }

    measure()
    const observer = new ResizeObserver(measure)
    for (const element of [bar, brand, tools]) observer.observe(element)
    document.fonts.addEventListener('loadingdone', measure)
    return () => {
      observer.disconnect()
      document.fonts.removeEventListener('loadingdone', measure)
    }
  }, [mobile])

  useEffect(() => {
    if (!expanded) return
    function dismiss(event: PointerEvent) {
      if (!(event.target instanceof Node) || panel.current?.contains(event.target) || menu.current?.contains(event.target)) return
      setExpanded(false)
    }
    document.addEventListener('pointerdown', dismiss)
    return () => document.removeEventListener('pointerdown', dismiss)
  }, [expanded])

  const marketplace = pages.find((page) => isPageActive(page, pathname))?.marketplace
  const marketplaceName = marketplace && marketplaceNames[marketplace]
  const initials = profile.full_name.trim().split(/\s+/).slice(0, 2)
    .map((word) => Array.from(word)[0]).join('').toUpperCase() || 'CS'
  const profileActive = isPageActive(profilePage, pathname)

  const avatar = (
    <a className={`bar-action bar-avatar${profileActive ? ' active' : ''}`} href={legacyPageUrl(profilePage.path).href}
      aria-label="Открыть профиль пользователя" title={profile.full_name}>
      <span aria-hidden="true">{initials}</span>
    </a>
  )

  return (
    <header ref={header} id="app-header" className={`sidebar app-header${marketplace ? ` marketplace-${marketplace}` : ''}`}
      onKeyDown={(event) => {
        if (event.key === 'Escape' && expanded) {
          setExpanded(false)
          menu.current?.focus()
        }
      }}>
      <div className="bar-brand">
        <RocketMark rocketRef={rocketRef} />
        {marketplaceName && <span className="marketplace-badge ui-marketplace-badge">{marketplaceName}</span>}
      </div>
      {mobile && (
        <div className="bar-tools">
          {avatar}
          <button type="button" className="bar-action" ref={menu} aria-label="Меню" aria-expanded={expanded}
            aria-controls="bar-panel" onClick={() => setExpanded(!expanded)}>
            <Icon name={expanded ? 'close' : 'menu'} />
          </button>
        </div>
      )}
      <div className="bar-panel" id="bar-panel" ref={panel} hidden={mobile && !expanded}
        onClick={(event) => {
          if (event.target instanceof Element && event.target.closest('a')) setExpanded(false)
        }}>
        {(!mobile || expanded) && (
          <Navigation key={String(compact)} pathname={pathname} store={profile.first_store_slug} />
        )}
        <div className="bar-tools">
          <a className={`bar-action${isPageActive(adminPage, pathname) ? ' active' : ''}`}
            href={legacyPageUrl(adminPage.path).href} title="Админ-панель" aria-label="Админ-панель">
            <Icon name="admin" /><span>Админ-панель</span>
          </a>
          {document.fullscreenEnabled && <FullscreenButton onSuccess={() => setExpanded(false)} />}
          <a className={`bar-action${isPageActive(integrationsPage, pathname) ? ' active' : ''}`}
            href={legacyPageUrl(integrationsPage.path).href} title="Интеграции и выгрузки" aria-label="Интеграции и выгрузки">
            <Icon name="integrations" /><span>Интеграции и выгрузки</span>
          </a>
          {canManageFeatureToggles(profile.id) && (
            <NavLink className="bar-action" to={featureTogglesPage.path} aria-label={featureTogglesPage.label} title={featureTogglesPage.label} end>
              <Icon name="features" /><span>{featureTogglesPage.label}</span>
            </NavLink>
          )}
          {!mobile && avatar}
          <button className="bar-action" type="button" onClick={onLogout} disabled={pending} aria-label="Выйти" title="Выйти">
            <Icon name="logout" /><span>Выйти</span>
          </button>
        </div>
      </div>
    </header>
  )
}
