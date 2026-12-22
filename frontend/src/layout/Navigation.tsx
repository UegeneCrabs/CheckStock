import { useEffect, useRef, useState } from 'react'
import type { KeyboardEvent, ReactNode } from 'react'
import { generatePath, NavLink } from 'react-router'
import { legacyPageUrl } from '../legacy-navigation'
import {
  accessDeniedPage,
  agentPages,
  analyticsGroups,
  arrivalsPage,
  economicsPages,
  isPageActive,
  operationsPage,
  ozonAnalyzerPath,
  ozonEconomicsPath,
  reportPages,
  stockPages,
  yandexEconomicsPath,
  yandexFinanceUrl,
} from '../pages'
import type { Page } from '../pages'
import { Icon } from './Icon'
import type { IconName } from './Icon'

type GroupId = 'stock' | 'analytics' | 'unit-1c' | 'reports' | 'finance-reports' | 'agents'

interface NavGroupProps {
  id: GroupId
  icon: IconName
  label: string
  active?: boolean
  open: boolean
  close: () => void
  toggle: () => void
  children: ReactNode
}

function NavGroup({ id, icon, label, active, open, close, toggle, children }: NavGroupProps) {
  const trigger = useRef<HTMLButtonElement>(null)
  const submenuId = `nav-${id}-submenu`

  function handleEscape(event: KeyboardEvent) {
    if (event.key !== 'Escape' || !open) return
    event.stopPropagation()
    close()
    trigger.current?.focus()
  }

  return (
    <div className="bar-group" onKeyDown={handleEscape}>
      <button
        ref={trigger}
        className={`bar-action${active ? ' active' : ''}`}
        type="button"
        aria-label={label}
        aria-expanded={open}
        aria-controls={submenuId}
        onClick={toggle}
      >
        <Icon name={icon} />
        <span>{label}</span>
        <Icon name="chevron" />
      </button>
      <div id={submenuId} className="bar-submenu" hidden={!open}>
        {children}
      </div>
    </div>
  )
}

function PageLinks({ pages, pathname, store }: {
  pages: readonly Page[]; pathname: string; store?: string | null
}) {
  return pages.map((page) => {
    const to = page === operationsPage
      ? (store ? generatePath(operationsPage.path, { slug: encodeURIComponent(store) }) : accessDeniedPage.path)
      : page.path
    if (to === ozonAnalyzerPath || to === ozonEconomicsPath || to === yandexEconomicsPath) {
      return <NavLink key={page.path} className="bar-row" to={to} end>{page.label}</NavLink>
    }
    const active = isPageActive({ ...page, path: to }, pathname)
    const href = legacyPageUrl(to).href
    return <a key={page.path} className={`bar-row${active ? ' active' : ''}`} href={href}>{page.label}</a>
  })
}

function AnalyticsBranch({ group, pathname }: { group: typeof analyticsGroups[number]; pathname: string }) {
  const [open, setOpen] = useState(false)
  const { marketplace, label, pages } = group
  const id = `nav-analytics-${marketplace}`
  const active = pages.some((page) => isPageActive(page, pathname))

  return (
    <div
      onKeyDown={(event) => {
        if (event.key !== 'Escape' || !open) return
        event.stopPropagation()
        setOpen(false)
        event.currentTarget.querySelector('button')?.focus()
      }}
    >
      <button
        className={`bar-row${active ? ' active' : ''}`}
        type="button"
        aria-controls={id}
        aria-expanded={open}
        onClick={() => setOpen(!open)}
      >
        {label}
        <Icon name="chevron" />
      </button>
      <div id={id} className="bar-children" role="group" aria-label={label} hidden={!open}>
        <PageLinks pages={pages} pathname={pathname} />
      </div>
    </div>
  )
}

export function Navigation({ pathname, store }: { pathname: string; store: string | null }) {
  const [openGroup, setOpenGroup] = useState<GroupId | null>(null)
  const nav = useRef<HTMLElement>(null)

  useEffect(() => {
    function closeOnOutsideClick(event: PointerEvent) {
      if (event.target instanceof Node && !nav.current?.contains(event.target)) setOpenGroup(null)
    }
    document.addEventListener('pointerdown', closeOnOutsideClick)
    return () => {
      document.removeEventListener('pointerdown', closeOnOutsideClick)
    }
  }, [])

  function group(id: GroupId, groupPages: readonly Page[] = []) {
    return {
      id,
      active: groupPages.some((page) => isPageActive(page, pathname)),
      open: openGroup === id,
      close: () => setOpenGroup(null),
      toggle: () => setOpenGroup((current) => current === id ? null : id),
    }
  }

  return (
    <nav ref={nav} className="bar-nav" aria-label="Основная навигация"
      onClick={(event) => {
        if (event.target instanceof Element && event.target.closest('a')) setOpenGroup(null)
      }}>
      <NavGroup {...group('stock', stockPages)} icon="stock" label="Сток">
        <PageLinks pages={stockPages} pathname={pathname} store={store} />
      </NavGroup>
      <a className={`bar-action${isPageActive(arrivalsPage, pathname) ? ' active' : ''}`}
        href={legacyPageUrl(arrivalsPage.path).href} aria-label={arrivalsPage.label}>
        <Icon name="calendar" />
        <span>{arrivalsPage.label}</span>
      </a>
      <NavGroup {...group('analytics', analyticsGroups.flatMap(({ pages }) => pages))} icon="analytics" label="Аналитика">
        {openGroup === 'analytics' && analyticsGroups.map(group => (
          <AnalyticsBranch key={group.marketplace} group={group} pathname={pathname} />
        ))}
      </NavGroup>
      <NavGroup {...group('unit-1c', economicsPages)} icon="economics" label="Юнит-экономика 1С">
        <PageLinks pages={economicsPages} pathname={pathname} />
      </NavGroup>
      <NavGroup {...group('reports', reportPages)} icon="reports" label="Отчёты">
        <PageLinks pages={reportPages} pathname={pathname} />
      </NavGroup>
      <NavGroup {...group('finance-reports')} icon="finance" label="Финансовые отчёты">
        <a className="bar-row" href={yandexFinanceUrl} target="_blank" rel="noopener noreferrer"
          title="Открыть финансовые отчёты Яндекса в новой вкладке">
          Яндекс
        </a>
      </NavGroup>
      <NavGroup {...group('agents', agentPages)} icon="agents" label="API и интеграции">
        <PageLinks pages={agentPages} pathname={pathname} />
      </NavGroup>
    </nav>
  )
}
