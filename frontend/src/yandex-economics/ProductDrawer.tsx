import { useEffect, useRef, useState } from 'react'
import type { KeyboardEvent } from 'react'
import { Photo } from '../unit-economics/ui'
import { ApiError, calculationPath, useYandexResource, valueLabels } from './api'
import type { AddressedCalculation, Calculations, Period, Prices } from './api'
import { format, numeric } from './products'
import type { Product } from './products'
import { ProductHistory } from './ProductHistory'

const fields = [
  'seller_price', 'buyer_price', 'pay_price', 'plan_drr', 'buyout_percent',
  'advertising_per_buyout', 'purchase_price', 'fulfillment_cost',
] as const
const detailedFields = ['commission_percent', 'payment_acceptance', 'acquiring_percent', 'vat_percent', 'usn_percent',
  'logistics_total'] as const
const parameterGroups = [
  { name: 'Комиссии и налоги', keys: ['commission_percent', 'payment_acceptance', 'acquiring_percent', 'vat_percent', 'usn_percent'] },
  { name: 'Продажи и реклама', keys: ['seller_price', 'buyer_price', 'pay_price', 'buyout_percent', 'plan_drr'] },
  { name: 'Логистика', keys: ['logistics_total', 'volume_l', 'delivery_customer', 'middle_mile', 'delivery_other',
    'logistics_returns', 'transit_cost', 'length', 'width', 'height', 'weight'] },
  { name: 'Прочие расходы', keys: ['company_commission_percent', 'loss_percent', 'disposal_cost'] },
] as const
const costLabels: Record<string, string> = {
  commission: 'Комиссия ЯМ', payment_acceptance: 'Приём платежа', acquiring: 'Перевод платежа',
  vat: 'НДС', usn: 'УСН', purchase: 'Закупочная стоимость', fulfillment: 'Затраты на ФФ',
  logistics: 'Логистика', delivery: 'Доставка', transit: 'Транзит', returns: 'Возвраты',
  repeat_delivery: 'Повторная доставка', advertising: 'Реклама', company_commission: 'Комиссия компании',
  loss: 'Потери', disposal: 'Утилизация', payment: 'Платёж',
}

function priceSource(key: keyof typeof valueLabels, price: Prices | undefined) {
  if (key !== 'seller_price' && key !== 'buyer_price' && key !== 'pay_price') return undefined
  if (numeric(price?.[key]) === null) return 'Нет цены или сохранённой скидки'
  if (key === 'seller_price') return price?.seller_fresh ? 'API: цена продавца' : 'Последняя цена продавца из API'
  if (key === 'buyer_price') return price?.buyer_estimated ? 'Расчётная: по последнему СПП' : 'Витрина: цена с СПП'
  return price?.pay_estimated ? 'Расчётная: по последней скидке Пэй' : 'Витрина: цена с Пэй'
}

function Calculator({ calculation }: { calculation: AddressedCalculation }) {
  const [detailed, setDetailed] = useState(false)
  const config = calculation.ym_economics
  const result = config?.calculator_result ?? config?.result
  const values = config?.calculator_values ?? config?.values
  const price = calculation.price_check
  return <section className="ue1c-calculator ym-economics">
    <header className="ue1c-calculator-head">
      <h3>Расчёт чистой прибыли</h3>
      <label className="ue1c-calculator-mode">
        <span>Подробный расчёт</span>
        <input type="checkbox" role="switch" aria-controls="yandex-calculator-inputs"
          checked={detailed} onChange={event => setDetailed(event.target.checked)} />
        <i aria-hidden="true" />
      </label>
    </header>
    <div className="ym-scheme-row">Модель работы · {config?.scheme ?? 'FBY'}</div>
    <div className="ue1c-calculator-body">
      <div className="ue1c-calculator-inputs" id="yandex-calculator-inputs">
        {(detailed ? [...fields, ...detailedFields] : fields).map(key => {
          const [label, unit] = valueLabels[key]
          const source = priceSource(key, price)
          const sourceId = source ? `yandex-price-source-${key}` : undefined
          const estimated = (key === 'buyer_price' && price?.buyer_estimated) || (key === 'pay_price' && price?.pay_estimated)
          return <label className="ue1c-calculator-row" key={key}>
            <span>{label}{estimated && <small> · оценка</small>}
              {source && <small id={sourceId} className="ym-price-source">{source}</small>}
            </span>
            <span className="ue1c-calculator-field">
              <input aria-label={label} aria-describedby={sourceId} value={format(values?.[key])} readOnly /><b>{unit}</b>
            </span>
          </label>
        })}
      </div>
      <aside className="ue1c-calculator-results">
        <div><span>Чистая прибыль</span><strong className={Number(result?.margin) < 0 ? 'is-negative' : undefined}>
          {format(result?.margin, '₽')}
        </strong></div>
        <div><span>ROI</span><strong className={Number(result?.roi) < 0 ? 'is-negative' : undefined}>{format(result?.roi, '%')}</strong></div>
        {(result?.messages ?? []).map(message => <p key={message}>{message}</p>)}
      </aside>
    </div>
    <footer className="ue1c-calculator-actions">
      <button type="button" className="ue1c-break-even" disabled>Цена без убытка</button>
      <button type="button" className="ue1c-save-price" disabled>Сохранить цену</button>
    </footer>
  </section>
}

function ParameterGroup({ name, values }: { name: string; values: string[][] }) {
  return <section className="ue1c-parameter-group">
    <h4>{name}</h4>
    <dl className="ym-costs">
      {values.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
    </dl>
  </section>
}

function Parameters({ product, calculation, period }: {
  product: Product; calculation: AddressedCalculation; period: Period
}) {
  const config = calculation.ym_economics
  const values = config?.values
  const costs = Object.entries(config?.result?.costs ?? {})
  const actual = calculation.economics_7d
  return <>
    <div className="ue1c-section-head"><h3>Параметры расчёта</h3><span>Яндекс Маркет</span></div>
    <div className="ue1c-parameter-groups">
      <ParameterGroup name="Товар" values={[
        ['Категория', values?.category_name || '—'], ['Артикул', product.article], ['Баркод', product.barcode],
        ['Магазин', product.store], ['Закупочная стоимость', format(values?.purchase_price, '₽')],
        ['Затраты на ФФ', format(values?.fulfillment_cost, '₽')], ['Модель работы', config?.scheme ?? 'FBY'],
        ['Доступно к продаже', format(product.stock?.sellable)], ['В пути', format(product.stock?.inbound, '', product.stock?.inbound_partial)],
      ]} />
      {parameterGroups.map(({ name, keys }) => <ParameterGroup key={name} name={name} values={keys.map(key => {
        const [label, unit] = valueLabels[key]
        return [label, format(values?.[key], unit)]
      })} />)}
      <ParameterGroup name="Экономика за выбранный период" values={[
        ['Период', period.period_from + ' — ' + period.period_to], ['Прибыль', format(actual?.margin, '₽')],
        ['ROI', format(actual?.roi, '%')], ['Общий ДРР', format(calculation.advertising?.drr, '%')],
        ['Реклама', format(calculation.advertising?.spend, '₽')],
        ['Дней с данными', format(actual?.margin_coverage?.days) + ' / ' + period.period_days],
      ]} />
      <ParameterGroup name="Расходы по расчёту" values={costs.flatMap(([key, cost]) => {
        if (!(key in costLabels) && numeric(cost) === null) return []
        return [[costLabels[key] ?? key, format(cost, '₽')]]
      })} />
    </div>
  </>
}

const tabs = [['economics', 'Экономика'], ['params', 'Параметры 1С']] as const
type Tab = typeof tabs[number][0]

export function ProductDrawer({ product, period, onClose }: { product: Product; period: string; onClose: () => void }) {
  const [tab, setTab] = useState<Tab>('economics')
  const { state, retry } = useYandexResource<Calculations<AddressedCalculation>>(
    calculationPath(period, { store_slug: product.storeSlug, article: product.article }),
  )
  const closeButton = useRef<HTMLButtonElement>(null)
  const tabList = useRef<HTMLDivElement>(null)
  const body = useRef<HTMLDivElement>(null)
  const response = state.status === 'ready' ? state.data : undefined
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

  function moveTab(event: KeyboardEvent<HTMLButtonElement>) {
    if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return
    event.preventDefault()
    const next = event.key === 'Home' || (event.key !== 'End' && tab === 'params') ? 'economics' : 'params'
    selectTab(next)
    tabList.current?.querySelector<HTMLButtonElement>(`#yandex-tab-${next}`)?.focus()
  }

  return <>
    <div className="ue1c-overlay is-open" aria-hidden="true" onClick={onClose} />
    <aside className="ue1c-drawer is-open" aria-labelledby="yandex-drawer-title">
      <header className="ue1c-drawer-head">
        <Photo className="ue1c-drawer-thumb" src={product.image} name={product.title} />
        <div>
          <h2 id="yandex-drawer-title" title={product.title}>{product.title}</h2>
          <div className="ue1c-drawer-meta">{product.store} · <span>Арт. <strong>{product.article}</strong></span>
            {' · ★ '}{product.rating} · {product.reviews} отзывов</div>
        </div>
        <button type="button" className="ue1c-close" aria-label="Закрыть" ref={closeButton} onClick={onClose}>×</button>
      </header>
      <div className="ue1c-drawer-tabs" role="tablist" aria-label="Карточка товара" ref={tabList}>
        {tabs.map(([key, label]) => <button key={key} id={`yandex-tab-${key}`} type="button" role="tab"
          aria-selected={tab === key} aria-controls={`yandex-panel-${key}`} tabIndex={tab === key ? 0 : -1}
          className={`ue1c-drawer-tab${tab === key ? ' is-active' : ''}`}
          onClick={() => selectTab(key)} onKeyDown={moveTab}>{label}</button>)}
      </div>
      <div className="ue1c-drawer-body" ref={body}>
        {state.status === 'loading' && <div className="ue1c-load-state" role="status">
          <i aria-hidden="true" />Загружаем данные товара…
        </div>}
        {missing && <div className="ue1c-empty" role="alert">Товар не найден.</div>}
        {state.status === 'error' && !missing && <div className="ue1c-load-state ue1c-load-state--error" role="alert">
          <strong>Не удалось загрузить карточку</strong>
          {state.error instanceof Error && <span>{state.error.message}</span>}
          <button type="button" onClick={retry}>Повторить</button>
        </div>}
        {response && calculation && <>
          <section className="ue1c-tab-panel" id="yandex-panel-economics" aria-labelledby="yandex-tab-economics"
            role="tabpanel" hidden={tab !== 'economics'}>
            <Calculator calculation={calculation} />
            <ProductHistory history={calculation.ym_economics?.history} period={response} />
          </section>
          <section className="ue1c-tab-panel" id="yandex-panel-params" aria-labelledby="yandex-tab-params"
            role="tabpanel" hidden={tab !== 'params'}>
            <Parameters product={product} calculation={calculation} period={response} />
          </section>
        </>}
      </div>
    </aside>
  </>
}
