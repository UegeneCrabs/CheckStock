import { dateLabel } from '../dates'
import { valueLabels, type AddressedCalculation, type Period } from './api'
import { format, numeric, type Product } from './products'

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

function ParameterGroup({ name, values }: { name: string; values: string[][] }) {
  return <section className="ue1c-parameter-group">
    <h4>{name}</h4>
    <dl className="ym-costs">
      {values.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
    </dl>
  </section>
}

export function ProductParameters({ product, calculation, period }: {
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
        ['Период', dateLabel(period.period_from) + ' — ' + dateLabel(period.period_to)], ['Прибыль', format(actual?.margin, '₽')],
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
