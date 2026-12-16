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

export function Header({ profile, onLogout, pending }: HeaderProps) {
  const { pathname } = useLocation()
  const marketplace = pages.find((page) => isPageActive(page, pathname))?.marketplace
  const marketplaceName = marketplace && marketplaceNames[marketplace]
  const initials = profile.full_name.trim().split(/\s+/).slice(0, 2)
    .map((word) => Array.from(word)[0]).join('').toUpperCase() || 'CS'
  const profileActive = isPageActive(profilePage, pathname)

  return (
    <header id="app-header" className={`sidebar app-header${marketplace ? ` marketplace-${marketplace}` : ''}`}>
      <div className="sidebar-brand-row">
        <a className="brand" href={legacyPageUrl('/').href} aria-label="РАКЕТА — на главную">
          <span className="brand-mark">Р</span>
          <span className="brand-label">РАКЕТА</span>
        </a>
        {marketplaceName && <span className="marketplace-badge ui-marketplace-badge">{marketplaceName}</span>}
      </div>
      <Navigation key={pathname} pathname={pathname} store={profile.first_store_slug} />
      <div className="sidebar-bottom">
        <div className="nav-utility">
          <a className={`nav-item${isPageActive(adminPage, pathname) ? ' active' : ''}`}
            href={legacyPageUrl(adminPage.path).href} title="Админ-панель" aria-label="Админ-панель">
            <Icon name="admin" /><span>{adminPage.label}</span>
          </a>
          <a className={`nav-item${isPageActive(integrationsPage, pathname) ? ' active' : ''}`}
            href={legacyPageUrl(integrationsPage.path).href} title="Интеграции и выгрузки" aria-label="Интеграции и выгрузки">
            <Icon name="integrations" /><span>{integrationsPage.label}</span>
          </a>
          {canManageFeatureToggles(profile.id) && (
            <NavLink className="nav-item" to={featureTogglesPage.path} title={featureTogglesPage.label} end>
              <Icon name="admin" /><span>{featureTogglesPage.label}</span>
            </NavLink>
          )}
        </div>
        <div className={`profile${profileActive ? ' profile--active' : ''}`}>
          <a className={`profile-main${profileActive ? ' active' : ''}`} href={legacyPageUrl(profilePage.path).href}
            aria-label="Открыть профиль пользователя" title={profile.full_name}>
            <span className="avatar" aria-hidden="true">{initials}</span>
            <span className="profile-copy">
              <strong>{profile.full_name}</strong>
              <span className="profile-connection"><span className="live-dot" aria-hidden="true" />Подключено</span>
            </span>
          </a>
        </div>
        <div className="nav-utility">
          <button className="nav-item" type="button" onClick={onLogout} disabled={pending} aria-label="Выйти" title="Выйти">
            <Icon name="logout" /><span>Выйти</span>
          </button>
        </div>
      </div>
    </header>
  )
}
