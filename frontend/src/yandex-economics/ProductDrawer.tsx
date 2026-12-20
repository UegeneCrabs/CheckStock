import { useEffect, useRef, useState } from 'react'
import type { KeyboardEvent } from 'react'
import type { Product } from './demo'
import { ProductHistory } from './ProductHistory'

const fields = [
  ['Цена без СПП', '1000', '₽'], ['Цена с СПП', '900', '₽'], ['СПП, %', '10%'],
  ['Цена с картой Пэй', '855', '₽'], ['Скидка Яндекс Пэй, %', '5%'],
  ['ДРР с выкупом', '10', '%'], ['Процент выкупа', '80', '%'],
  ['Реклама на один выкуп', '45,00', '₽'], ['Закупочная стоимость', '500', '₽'], ['Затраты на ФФ', '75', '₽'],
] as const

const detailedFields = [
  ['Комиссия ЯМ, %', '12', '%'], ['Приём платежа (Эквайринг 2)', '18', '₽'],
  ['Перевод платежа (Эквайринг1)', '1,6', '%'], ['НДС, %', '20', '%'], ['УСН, %', '6', '%'],
  ['Логистика на один выкуп', '68', '₽'],
] as const

const costs = [
  ['Комиссия ЯМ', '120 ₽'], ['Логистика', '68 ₽'], ['Закупочная стоимость', '500 ₽'],
  ['Затраты на ФФ', '75 ₽'], ['Реклама', '45 ₽'],
]

type Scheme = 'FBY' | 'FBS'

function Calculator({ scheme, onScheme }: { scheme: Scheme; onScheme: (scheme: Scheme) => void }) {
  const [detailed, setDetailed] = useState(false)
  return <section className="ue1c-calculator ym-economics">
    <header className="ue1c-calculator-head">
      <h3>Расчёт чистой прибыли</h3>
      <div className="ue1c-calculator-tools">
        <label className="ue1c-calculator-mode">
          <span>Подробный расчёт</span>
          <input type="checkbox" role="switch" aria-controls="yandex-calculator-inputs"
            checked={detailed} onChange={event => setDetailed(event.target.checked)} />
          <i aria-hidden="true" />
        </label>
        <button className="ue1c-calculator-reset" type="button" disabled>Сбросить</button>
      </div>
    </header>
    <label className="ym-scheme-row">
      <span>Модель работы</span>
      <select className="ym-scheme" aria-label="Модель работы" value={scheme}
        onChange={event => onScheme(event.target.value === 'FBS' ? 'FBS' : 'FBY')}>
        <option>FBY</option><option>FBS</option>
      </select>
      <span>FBY и FBS используют общие данные и расчёт.</span>
    </label>
    <div className="ue1c-calculator-body">
      <div className="ue1c-calculator-inputs" id="yandex-calculator-inputs">
        {(detailed ? [...fields, ...detailedFields] : fields).map(([label, value, unit]) => unit
          ? <label className="ue1c-calculator-row" key={label}><span>{label}</span>
            <span className="ue1c-calculator-field"><input aria-label={label} value={value} readOnly /><b>{unit}</b></span>
          </label>
          : <div className="ue1c-calculator-row ym-computed-row" key={label}><span>{label}</span><strong>{value}</strong></div>)}
      </div>
      <aside className="ue1c-calculator-results">
        <div><span>Чистая прибыль</span><strong className="is-negative">-125,5 ₽</strong></div>
        <div><span>ROI</span><strong className="is-negative">-25,1%</strong></div>
      </aside>
    </div>
    <footer className="ue1c-calculator-actions">
      <button type="button" className="ue1c-break-even" disabled>Цена без убытка</button>
      <button type="button" className="ue1c-save-price" disabled>Сохранить цену</button>
    </footer>
  </section>
}

function Parameters({ product, scheme }: { product: Product; scheme: Scheme }) {
  const groups = [
    { name: 'Товар', values: [
      ['Категория', 'Демонстрационная категория ЯМ'], ['Категория проверена', '—'],
      ['Артикул', product.article], ['Баркод', product.barcode], ['Магазин', product.store],
      ['Закупочная стоимость', '500 ₽'], ['Затраты на ФФ', '75 ₽'], ['Модель работы', 'FBY / FBS — общий расчёт'],
    ] },
    { name: 'Комиссии и налоги', values: [
      ['Комиссия ЯМ, %', '12 %'], ['Приём платежа (Эквайринг 2)', '18 ₽'],
      ['Перевод платежа (Эквайринг1)', '1,6 %'], ['НДС, %', '20 %'], ['УСН, %', '6 %'],
      ['Комиссия по категории', '—'], ['Комиссия категории проверена', '—'],
    ] },
    { name: 'Продажи и реклама', values: [
      ['Цена без СПП', '1 000 ₽'], ['Цена с СПП', '900 ₽'], ['Процент выкупа', '80 %'],
      ['Общий ДРР · выбранный период', '10%'], ['Реклама · выбранный период', '1 000 ₽'],
    ] },
    { name: 'Логистика', values: [
      ['Логистика на один выкуп', '68 ₽'], ['Объём', '1,92 л'], ['Доставка покупателю', '—'],
      ['Средняя миля', '—'], ['Прочая доставка', '—'], ['Возвраты', '—'], ['Транзит', '—'],
      ['Длина', '20 см'], ['Ширина', '12 см'], ['Высота', '8 см'], ['Вес', '0,4 кг'],
    ] },
    { name: 'Прочие расходы', values: [
      ['Комиссия компании', '—'], ['Потери', '—'], ['Утилизация', '—'],
    ] },
  ]
  return <>
    <div className="ue1c-section-head"><h3>Параметры расчёта</h3><span>Яндекс Маркет</span></div>
    <div className="ue1c-parameter-groups">
      {groups.map(({ name, values }) => <section className="ue1c-parameter-group" key={name}>
        <h4>{name}</h4>
        <div className="ue1c-parameter-grid">
          {values.map(([label, value]) => <div className="ue1c-parameter" key={label}>
            <span>{label}</span><strong title={value}>{value}</strong>
          </div>)}
        </div>
      </section>)}
      <div className="ue1c-parameter-save">
        <span>Действующие параметры · {scheme}</span><span>Параметры задаёт администратор</span>
      </div>
      <section className="ue1c-parameter-group">
        <h4>Экономика за период</h4>
        <div className="ym-period is-incomplete">
          <strong>Экономика за 7 завершённых дней · {scheme}</strong>
          <span>Маржа: 1 200 ₽ · ROI: 24%</span><small>Дней с данными: 3/7</small>
          <small>01.10.2026 — 03.10.2026</small>
        </div>
      </section>
      <section className="ue1c-parameter-group">
        <h4>Расходы по расчёту</h4>
        <dl className="ym-costs">{costs.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
      </section>
    </div>
  </>
}

function PriceConfirmation({ product, onClose, closeButton }: {
  product: Product
  onClose: () => void
  closeButton: React.RefObject<HTMLButtonElement | null>
}) {
  return <div className="ue1c-modal-backdrop is-open">
    <section className="ue1c-modal" role="dialog" aria-modal="true" aria-labelledby="yandex-confirm-title">
      <header className="ue1c-modal-head">
        <div><h2 id="yandex-confirm-title">Подтвердите изменение цены</h2>
          <p>{product.store} · {product.article} · {product.title}</p></div>
        <button type="button" className="ue1c-close" aria-label="Закрыть подтверждение" ref={closeButton} onClick={onClose}>×</button>
      </header>
      <div className="ue1c-price-confirm-body">
        <strong className="ue1c-price-confirm-target">Цена продавца: 1 100 ₽</strong>
        <div className="ue1c-price-confirm-grid">
          <span>Цена без СПП</span><span className="is-old">1 000 ₽</span><span className="is-new">→ 1 100 ₽</span>
        </div>
        <p className="ue1c-price-confirm-warning">
          Изменится общая цена товара в кабинете Яндекс Маркета «{product.store}» для FBY и FBS.
          Индивидуальные цены магазинов и цены акций сохраняются. Цены покупателя и с Пэй определяет Маркет.
          Применение занимает несколько минут, возможен карантин цены.
        </p>
      </div>
      <footer className="ue1c-modal-foot">
        <button className="ue1c-modal-tool" type="button" onClick={onClose}>Отмена</button>
        <button className="ue1c-primary-button" type="button" disabled>Подтвердить и отправить</button>
      </footer>
    </section>
  </div>
}

const tabs = [['economics', 'Экономика'], ['params', 'Параметры 1С']] as const
type Tab = typeof tabs[number][0]

export function ProductDrawer({ product, initialPriceConfirmation, onClose }: {
  product: Product
  initialPriceConfirmation: boolean
  onClose: () => void
}) {
  const [tab, setTab] = useState<Tab>('economics')
  const [scheme, setScheme] = useState<Scheme>('FBY')
  const [confirming, setConfirming] = useState(initialPriceConfirmation)
  const closeButton = useRef<HTMLButtonElement>(null)
  const confirmClose = useRef<HTMLButtonElement>(null)
  const tabList = useRef<HTMLDivElement>(null)
  const body = useRef<HTMLDivElement>(null)

  useEffect(() => {
    (confirming ? confirmClose : closeButton).current?.focus()
  }, [confirming])

  useEffect(() => {
    function escape(event: globalThis.KeyboardEvent) {
      if (event.key !== 'Escape' || event.defaultPrevented) return
      event.preventDefault()
      if (confirming) setConfirming(false)
      else onClose()
    }
    document.addEventListener('keydown', escape)
    return () => document.removeEventListener('keydown', escape)
  }, [confirming, onClose])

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
    <aside className="ue1c-drawer is-open" aria-labelledby="yandex-drawer-title" inert={confirming}>
      <header className="ue1c-drawer-head">
        <div className="ue1c-drawer-thumb" aria-hidden="true">{product.thumbnail}</div>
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
        <section className="ue1c-tab-panel" id="yandex-panel-economics" aria-labelledby="yandex-tab-economics"
          role="tabpanel" hidden={tab !== 'economics'}>
          <Calculator scheme={scheme} onScheme={setScheme} />
          <ProductHistory />
        </section>
        <section className="ue1c-tab-panel" id="yandex-panel-params" aria-labelledby="yandex-tab-params"
          role="tabpanel" hidden={tab !== 'params'}>
          <Parameters product={product} scheme={scheme} />
        </section>
      </div>
    </aside>
    {confirming && <PriceConfirmation product={product} closeButton={confirmClose} onClose={() => setConfirming(false)} />}
  </>
}
