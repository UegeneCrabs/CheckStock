import type { Amount, Detail, PriceField, Result } from './api'

export const priceLabels: Record<PriceField, string> = {
  black_price: 'Цена с СПП', green_price: 'Цена с Кошельком', base_price: 'Цена поставщика', seller_price: 'Цена с учётом акции',
}

export const logisticsFields = ['forward', 'reverse', 'handling', 'last_mile', 'extra', 'markup', 'buyout_percent'] as const
export type LogisticsOverrides = Partial<Record<(typeof logisticsFields)[number], Amount | null>>
export interface LogisticsEstimate {inputs: LogisticsOverrides; total: Amount | null}

export type Scenario = Record<string, unknown> & {
  storage_amount?: Amount | null
  storage_fbs_only_zero?: boolean
  storage_manual?: boolean
  result?: Result & {margin_percent: Amount | null; missing: string[]}
  advertising_week?: NonNullable<Detail['calculator']>['advertising_week']
  new_product_costs?: Detail['new_product_costs']
  new_logistics_estimate?: LogisticsEstimate | null
  new_logistics_overrides?: LogisticsOverrides | null
}
export type Prices = Record<PriceField, Amount | null> & {
  commission_percent?: Amount | null; commission_amount?: Amount | null
  spp_percent?: Amount | null; wallet_percent?: Amount | null; action_discount_percent?: Amount | null
}
export interface PriceRequest {values: Prices; tariff_id?: string; product_tariff_id?: string}
export interface Calculation {values: Scenario; prices: PriceRequest}

export function originalStorage(product: Detail) {
  const amount = product.storage.snapshot?.per_unit
  if (amount != null) return amount
  if (product.storage.fbs_only_zero) return 0
  const current = product.current_economics?.calculation
  return product.new_product_costs?.storage && current?.issues?.includes('storage_estimated')
    ? current.inputs.storage_amount : null
}

export function originalCalculation(product: Detail): Calculation {
  const price = (key: PriceField) => product.price[key].state === 'conflict' ? null : product.price[key].amount
  const values: Scenario = {
    advertising_week: product.calculator?.advertising_week ?? null,
    seller_price: price('seller_price'), buyer_price: price('black_price'), wallet_price: price('green_price'),
    commission_amount: product.commission.amount, logistics_amount: product.logistics.snapshot?.actual_per_unit ?? null,
    logistics_cohorts: product.new_product_costs?.logistics ? null : product.logistics.snapshot?.cohorts ?? null,
    storage_amount: originalStorage(product),
    storage_fbs_only_zero: product.storage.fbs_only_zero === true, new_product_costs: product.new_product_costs,
    orders_count: product.calculator?.orders_count ?? null, other_spend: product.calculator?.other_spend ?? null,
    other_breakdown: product.calculator?.other_breakdown ?? null, turnover: product.calculator?.turnover ?? null,
    buyout_percent: product.calculator?.buyout_percent ?? null, click_spend: product.calculator?.click_spend ?? null,
    click_per_unit: product.calculator?.click_per_unit ?? null,
    order_per_unit: product.calculator?.order_per_unit ?? null,
    order_spend: product.calculator?.order_spend ?? null, click_drr: product.calculator?.clicks.drr ?? null,
    order_drr: product.calculator?.orders.drr ?? null, total_drr: product.calculator?.total_drr ?? null,
    other_drr: product.calculator?.other_drr ?? null, purchase: product.details.purchase_cost,
    fulfillment: product.details.fulfillment_cost, team_percent: product.details.team_commission_percent,
    ...product.cabinet?.expenses,
  }
  return {values, prices: {values: {
    black_price: price('black_price'), green_price: price('green_price'), base_price: price('base_price'),
    seller_price: price('seller_price'), commission_percent: product.commission.percent, commission_amount: product.commission.amount,
  }}}
}
