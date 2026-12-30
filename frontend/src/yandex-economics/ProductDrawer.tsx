import { useEffect, useRef, useState } from 'react'
import { PreviewNote, ProductHeader } from '../unit-economics/ProductHeader'
import { ApiError, calculationPath, useYandexResource } from './api'
import type { AddressedCalculation, Calculations } from './api'
import type { Product } from './products'
import { ProductParameters } from './ProductParameters'
import { calculatorPreview } from './calculatorPreview'
import { EconomicsBlocks } from './EconomicsBlocks'

function marketLink(product: Product) {
  const model = product.catalog?.mp_product_id?.trim() ?? ''
  const sku = product.catalog?.mp_sku?.trim() ?? ''
  if (/^[1-9]\d*$/.test(model)) {
    const query = /^[1-9]\d*$/.test(sku) ? '?sku=' + sku : ''
    return { href: 'https://market.yandex.ru/product/' + model + query }
  }
  const query = new URLSearchParams({ text: sku || product.title })
  return { title: 'Нет ID модели. Открыть поиск на Яндекс Маркете', href: 'https://market.yandex.ru/search?' + query }
}

const tabs = [['economics', 'Экономика'], ['params', 'Параметры 1С']] as const
type Tab = typeof tabs[number][0]

export function ProductDrawer({ product, period, onClose }: { product: Product; period: string; onClose: () => void }) {
  const [tab, setTab] = useState<Tab>('economics')
  const market = marketLink(product)
  const preview = import.meta.env.VITE_YANDEX_CALCULATOR_LIVE !== '1'
  const identity = { store_slug: product.storeSlug, article: product.article }
  const { state, retry } = useYandexResource<Calculations<AddressedCalculation>>(
    preview ? null : calculationPath(period, identity),
  )
  const closeButton = useRef<HTMLButtonElement>(null)
  const body = useRef<HTMLDivElement>(null)
  const response = preview ? calculatorPreview(identity) : state.status === 'ready' ? state.data : undefined
  const calculation = response?.calculations[0]
  const missing = (response && !calculation) || (state.status === 'error' && state.error instanceof ApiError && state.error.status === 404)

  useEffect(() => { closeButton.current?.focus() }, [])
  useEffect(() => {
    function escape(event: globalThis.KeyboardEvent) {
      if (event.key !== 'Escape' || event.defaultPrevented) return
      event.preventDefault()
      onClose()
    }
    document.addEventListener('keydown', escape)
    return () => document.removeEventListener('keydown', escape)
  }, [onClose])

  function selectTab(next: Tab) {
    setTab(next)
    if (body.current) body.current.scrollTop = 0
  }

  return <>
    <div className="ue1c-overlay is-open" aria-hidden="true" onClick={onClose} />
    <aside className="ue1c-drawer is-open" aria-labelledby="yandex-drawer-title">
      <ProductHeader marketplace="yandex" name={product.title} preview={preview} image={product.image}
        store={product.store} article={<strong>{product.article}</strong>}
        rating={product.rating} reviews={product.reviews} link={market}
        closeRef={closeButton} onClose={onClose} tabs={tabs} active={tab} onSelect={selectTab}
        panelId={key => 'yandex-panel-' + key} />
      <div className="ue1c-drawer-body" ref={body}>
        {!preview && state.status === 'loading' && <div className="ue1c-load-state" role="status">
          <i aria-hidden="true" />Загружаем данные товара…
        </div>}
        {missing && <div className="ue1c-empty" role="alert">Товар не найден.</div>}
        {state.status === 'error' && !missing && <div className="ue1c-load-state ue1c-load-state--error" role="alert">
          <strong>Не удалось загрузить карточку</strong>
          {state.error instanceof Error && <span>{state.error.message}</span>}
          <button type="button" onClick={retry}>Повторить</button>
        </div>}
        {response && calculation && <>
          {preview && <PreviewNote className="ym-preview-note" />}
          <section className="ue1c-tab-panel" id="yandex-panel-economics" aria-labelledby="yandex-tab-economics"
            role="tabpanel" hidden={tab !== 'economics'}>
            <EconomicsBlocks calculation={calculation} preview={preview} period={response} />
          </section>
          <section className="ue1c-tab-panel" id="yandex-panel-params" aria-labelledby="yandex-tab-params"
            role="tabpanel" hidden={tab !== 'params'}>
            <ProductParameters product={product} calculation={calculation} period={response} />
          </section>
        </>}
      </div>
    </aside>
  </>
}
