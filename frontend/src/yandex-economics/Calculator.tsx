import { useId, type ComponentPropsWithoutRef } from 'react'
import { PreviewCategory, CalculatorDetails, CalculatorFooter, CalculatorField, CalculatorLayout, CalculatorValue } from '../unit-economics/CalculatorLayout'
import { valueLabels } from './api'
import type { AddressedCalculation, Advertising as AdvertisingData, Amount, Prices } from './api'
import { format, numeric } from './products'

function priceSource(key: keyof typeof valueLabels, price: Prices | undefined) {
  if (key !== 'seller_price' && key !== 'buyer_price' && key !== 'pay_price') return undefined
  if (numeric(price?.[key]) === null) return 'Нет цены или сохранённой скидки'
  if (key === 'seller_price') return price?.seller_fresh ? 'API: цена продавца' : 'Последняя цена продавца из API'
  if (key === 'buyer_price') return price?.buyer_estimated ? 'Расчётная: по последнему СПП' : 'Витрина: цена с СПП'
  return price?.pay_estimated ? 'Расчётная: по последней скидке Пэй' : 'Витрина: цена с Пэй'
}

function valueInput(value: Amount | undefined, editable?: boolean): ComponentPropsWithoutRef<'input'> {
  return editable ? {
    placeholder: '—', defaultValue: numeric(value) ?? '',
  } : {value: format(value), readOnly: true}
}

function Field({ label, unit, value, source, estimated, editable }: {
  label: string; unit: string; value?: Amount; source?: string; estimated?: boolean; editable?: boolean
}) {
  const id = useId()
  return <CalculatorField label={<>{label}{estimated && <small> · оценка</small>}
      {source && <small id={id} className="ym-price-source">{source}</small>}
    </>} unit={unit} input={{...valueInput(value, editable), 'aria-label': label, 'aria-describedby': source ? id : undefined}} />
}

function Advertising({ ads }: { ads?: AdvertisingData }) {
  const incomplete = ads?.coverage?.complete === false
  const partialRate = ads?.drr_coverage?.complete === false
  return <section className="ym-wide">
    <table className="ym-channels">
      <caption>Реклама за выбранный период</caption>
      <thead><tr>
        {['Канал', 'ДРР', 'На единицу', 'Всего', 'Пояснение'].map(label => <th key={label} scope="col">{label}</th>)}
      </tr></thead>
      <tbody>{([
        ['Буст продаж', ads?.sales_drr, ads?.sales_spend, undefined, 'По выручке от продаж'],
        ['Буст показов', ads?.impressions_drr, ads?.impression_spend, undefined, 'По сумме заказов с учётом выкупа'],
        ['Все каналы', ads?.drr, ads?.spend, ads?.per_delivery, 'Расход на единицу по обоим каналам'],
      ] as const).map(([name, rate, total, each, note]) => <tr key={name}>
        <th scope="row">{name}</th>
        <td>{format(rate, '%')}</td>
        <td>{format(each, '₽')}</td>
        <td>{format(total, '₽', incomplete)}</td>
        <td>{note}</td>
      </tr>)}</tbody>
    </table>
    {incomplete && <p>Данные по расходам неполные. {ads.coverage?.reasons?.join(' ')}</p>}
    {partialRate && <p>Данные для ДРР неполные. {ads.drr_coverage?.reasons?.join(' ')}</p>}
  </section>
}

export function Calculator({ calculation, preview, detailed }: {
  calculation: AddressedCalculation; preview: boolean; detailed: boolean
}) {
  const config = calculation.ym_economics
  const result = config?.calculator_result ?? config?.result
  const values = config?.calculator_values ?? config?.values
  const price = calculation.price_check

  function field(key: keyof typeof valueLabels) {
    const [label, unit] = valueLabels[key]
    const estimated = (key === 'buyer_price' && price?.buyer_estimated) || (key === 'pay_price' && price?.pay_estimated)
    return <Field key={key} label={label} unit={unit} value={values?.[key]}
      source={preview ? undefined : priceSource(key, price)} estimated={estimated}
      editable={preview} />
  }

  function resultValue(value: Amount | undefined, unit: string) {
    return <strong className={Number(value) < 0 ? 'is-negative' : undefined}>{format(value, unit)}</strong>
  }

  function pair(key: keyof typeof valueLabels, cost: string) {
    return <div className="ym-pair">
      {field(key)}
      <CalculatorValue aria-label={valueLabels[key][0] + ', сумма'} unit="₽"
        {...valueInput(result?.costs?.[cost], preview && key === 'commission_percent')} />
    </div>
  }

  return <>
    <CalculatorLayout inputsId="yandex-calculator-inputs" detailsId="yandex-details"
      summary={{
        profit: resultValue(result?.margin, '₽'),
        margin: resultValue(result?.margin_percent, '%'),
        roi: resultValue(result?.roi, '%'),
        drr: preview ? format(calculation.advertising?.drr, '%') : undefined,
        messages: result?.messages,
      }}
      prices={<>
        {field('seller_price')}{field('buyer_price')}{field('pay_price')}
        <Field label="Текущий минимум" unit="₽" />
        <Field label="Новый минимум" unit="₽" editable={preview} />
      </>}
      expenses={<>
        {field('purchase_price')}{field('fulfillment_cost')}{field('plan_drr')}
        {field('buyout_percent')}{field('advertising_per_buyout')}
      </>}
      detailed={detailed}
      details={<CalculatorDetails
        discounts={<>
          <Field label="Скидка СПП" unit="%" value={price?.spp_percent} editable={preview} />
          <Field label="Скидка Пэй" unit="%" value={price?.pay_discount_percent} editable={preview} />
        </>}
        taxes={<>
          {pair('vat_percent', 'vat')}{pair('usn_percent', 'usn')}
        </>}
        fees={<>
          {pair('commission_percent', 'commission')}
          {pair('company_commission_percent', 'company_commission')}
          {field('payment_acceptance')}
          {pair('acquiring_percent', 'acquiring')}
        </>}
        costs={<>
          <Field label="Хранение" unit="₽" />
          {pair('loss_percent', 'loss')}{field('disposal_cost')}
        </>}
        delivery={<>
          {field('logistics_total')}{field('delivery_customer')}{field('middle_mile')}{field('delivery_other')}
          {field('transit_cost')}{field('logistics_returns')}{field('volume_l')}
          <Field label="Пояснение к логистике" unit="" />
        </>}
        deliveryInfo={<div className="ym-delivery-info" role="group" aria-label="Детали логистики">
          <Field label="Маршрут" unit="" />
          <Field label="Оценка" unit="" />
        </div>}
        category={preview ? <PreviewCategory options={[values?.category_name || 'Техника для кухни',
          'Посуда для кухни', 'Техника для дома', 'Товары для праздника']} /> : <>
          <div className="ym-actions">
            <input type="search" aria-label="Поиск категории" placeholder="Поиск категории" disabled={!preview} />
            <select aria-label="Выбор категории" disabled={!preview}><option>{values?.category_name || '—'}</option></select>
          </div>
        </>}
        advertising={<Advertising ads={calculation.advertising} />}
      />}
    />
    <CalculatorFooter preview={preview} disabled={!preview}
      note={!preview && <p>Режим просмотра. Изменение данных и операции с ценами недоступны.</p>} />
  </>
}
