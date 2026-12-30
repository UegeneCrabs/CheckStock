import { useRef, type KeyboardEvent, type ReactNode, type Ref } from 'react'
import { DrawerResize } from './DrawerResize'
import { Photo } from './ui'
import './ProductHeader.css'

type HeaderProps<Tab extends string> = {
  marketplace: 'ozon' | 'yandex'
  name: string
  image: string | null
  preview: boolean
  store: string
  article: ReactNode
  rating?: string
  reviews?: string
  link?: {href: string; title?: string}
  closeRef?: Ref<HTMLButtonElement>
  onClose: () => void
  tabs: ReadonlyArray<readonly [Tab, string]>
  active: Tab
  onSelect: (key: Tab) => void
  panelId: (key: Tab) => string
}

const plural = new Intl.PluralRules('ru')
function reviewLabel(count: string) {
  const form = plural.select(Number(String(count).replace(/\s/g, '')))
  return form === 'one' ? 'отзыв' : form === 'few' ? 'отзыва' : 'отзывов'
}

export function ProductHeader<Tab extends string>({
  marketplace, name, image, preview, store, article, rating, reviews, link, closeRef, onClose, tabs, active, onSelect, panelId,
}: HeaderProps<Tab>) {
  const tabList = useRef<HTMLDivElement>(null)
  function moveTab(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return
    event.preventDefault()
    const step = event.key === 'ArrowLeft' ? -1 : 1
    const next = event.key === 'Home' ? 0 : event.key === 'End' ? tabs.length - 1
      : (index + step + tabs.length) % tabs.length
    onSelect(tabs[next][0])
    tabList.current?.querySelectorAll<HTMLButtonElement>('[role="tab"]')[next]?.focus()
  }

  return <>
    <DrawerResize preferenceKey={'checkstock.' + marketplace + '.unitEconomics.drawerWidth.v1'} />
    <header className="ue1c-drawer-head ue-product-header">
      {!preview && <Photo className="ue1c-drawer-thumb" src={image} name={name} />}
      <div className="ue-product-identity">
        <h2 id={marketplace + '-drawer-title'} title={name}>{name}</h2>
        <div className="ue1c-drawer-meta">
          <span className="ue-product-meta">{store} · Арт. {article}
            {rating && rating !== '—' && <> · ★ {rating}</>}
            {reviews && reviews !== '—' && <> · {reviews} {reviewLabel(reviews)}</>}</span>
          {link && <a className="ue1c-drawer-product-link" href={link.href} target="_blank" rel="noopener noreferrer"
            title={link.title} aria-label={'Карточка товара на ' + (marketplace === 'ozon' ? 'Ozon' : 'ЯМ') + ' в новой вкладке'}>Карточка товара <span aria-hidden="true">↗</span></a>}
        </div>
      </div>
      <button type="button" className="ue1c-close" aria-label="Закрыть" ref={closeRef} onClick={onClose}>×</button>
    </header>
    {tabs.length > 0 && <div className="ue1c-drawer-tabs" role="tablist" aria-label="Карточка товара" ref={tabList}>
      {tabs.map(([key, label], index) => <button key={key} id={marketplace + '-tab-' + key} type="button" role="tab"
        aria-selected={active === key} aria-controls={panelId(key)} tabIndex={active === key ? 0 : -1}
        className={'ue1c-drawer-tab' + (active === key ? ' is-active' : '')}
        onClick={() => onSelect(key)} onKeyDown={event => moveTab(event, index)}>{label}</button>)}
    </div>}
  </>
}

export function PreviewNote({className}: {className: string}) {
  return <div className={'ue-preview-note ' + className}>
    <strong>Демонстрационные данные</strong> · Без пересчёта и сохранения
  </div>
}
