import type { AddressedCalculation, Calculations, Identity } from './api'

const prices = { seller_price: 2000, buyer_price: 1800, pay_price: 1710 }

export function calculatorPreview(product: Identity): Calculations<AddressedCalculation> {
  return {
    period_from: '2026-12-22', period_to: '2026-12-28', period_days: 7, period_mode: 'preset',
    calculations: [{
      ...product,
      price_check: { ...prices, seller_fresh: true, spp_percent: 10, pay_discount_percent: 5 },
      advertising: { sales_drr: 4, sales_spend: 1600, impressions_drr: 2, impression_spend: 800,
        drr: 6, spend: 2400, per_delivery: 120 },
      economics_7d: { margin: 8000, roi: 50, margin_coverage: { complete: true, days: 7 } },
      ym_economics: {
        scheme: 'FBY',
        values: {
          ...prices, purchase_price: 800, fulfillment_cost: 35, plan_drr: 6, buyout_percent: 92,
          advertising_per_buyout: 120, commission_percent: 12, company_commission_percent: 2,
          acquiring_percent: 1.5, payment_acceptance: 5, vat_percent: 0, usn_percent: 6,
          logistics_total: 190, delivery_customer: 80, middle_mile: 60, delivery_other: 10,
          transit_cost: 25, logistics_returns: 15, volume_l: 4, length: 40, width: 10, height: 10,
          weight: 1.2, loss_percent: 1, disposal_cost: 0, category_name: 'Техника для кухни',
        },
        result: { margin: 400, margin_percent: 20, roi: 50,
          costs: { commission: 240, company_commission: 40, acquiring: 30, vat: 0, usn: 120,
            payment_acceptance: 5, purchase: 800, fulfillment: 35, logistics: 190, advertising: 120, loss: 20 } },
        history: Array.from({length: 30}, (_, index) => {
          const count = [2, 3, 1, 4, 3, 5, 2][(index + 5) % 7]
          return {
            day: new Date(Date.UTC(2026, 11, index - 1)).toISOString().slice(0, 10),
            orders_count: count, expected_buyouts: count * [0.85, 0.96, 0.9][index % 3],
            advertising_spend: [280, 390, 240, 460, 310, 420, 300][index % 7], profit: count * [350, 425, 390, 300][index % 4], complete: true,
          }
        }),
      },
    }],
  }
}
