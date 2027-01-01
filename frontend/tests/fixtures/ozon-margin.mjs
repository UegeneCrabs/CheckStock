export const day = '2026-12-29'
export const prior = '2026-12-28'
const today = '2027-01-01'

const terms = {
  A: {name: 'Рация', turnover: 20000, buyouts: 3, spend: 2952.88, profit: 4547.12, unit: 1515.71, roi: 151.57},
  B: {name: 'Фонарь', turnover: 16905.76, buyouts: 2, spend: 0, profit: 5452.88, unit: 2726.44, roi: 272.64},
  C: {name: 'Наушники', turnover: 0, buyouts: 0, spend: 40, profit: -40, unit: null, roi: null},
  F: {name: 'Бинокль', turnover: 20000, buyouts: 3, spend: 0, profit: null, unit: null, roi: null},
}

export function marginProduct(article, {twoDays = false, missingCpo = false, linked = false} = {}) {
  const {name, turnover, buyouts, spend, profit, unit, roi} = terms[article]
  const missingPrice = article === 'F'
  const dates = twoDays ? [prior, day] : [day]
  const linkedToArticle = linked && article === 'A'
  const daySpend = linkedToArticle ? 3012.82 : missingCpo ? 1952.88 : spend
  const periodSpend = twoDays ? (missingCpo ? 4905.76 : 5905.76) : daySpend
  const knownProfit = linkedToArticle ? 4487.18 : profit
  const daily = dates.map(date => {
    const missing = date === day && missingCpo ? ['advertising_spend'] : missingPrice ? ['seller_price'] : []
    return {day: date, missing, issues: [], profit: missing.length ? null : knownProfit}
  })
  const missingDates = daily.filter(item => item.missing.length).map(item => item.day)
  const complete = !missingDates.length
  const days = dates.length - missingDates.length
  const coverage = {days, dates: dates.filter(date => !missingDates.includes(date)), expected_days: dates.length,
    complete, missing_dates: missingDates, partial_dates: [], stale: false}
  const adCoverage = {...coverage, days: dates.length, dates, complete: linked, missing_dates: [], partial_dates: linked ? [] : dates}
  const margin = twoDays && !missingCpo ? 9094.24 : daily[0].profit
  return {
    store_slug: 'S', store_name: 'Магазин S', id: article, article, name, stock_paused: false,
    tag_data: {}, data_issues: [], period_issues: daily.flatMap(item => item.missing), calculation_incomplete: missingPrice,
    stock: {total: 2, fbs: 1, fbo: 1, fulfillment: 0, fulfillment_locations: []},
    current_economics: {
      period_to: today, turnover, margin: unit, roi, advertising_spend: spend, expected_buyouts: buyouts,
      day_profit: profit, day_purchase_value: buyouts * 1000, complete: !missingPrice, daily_complete: !missingPrice,
      calculation: {inputs: {purchase: 1000}, missing: missingPrice ? ['seller_price'] : [], issues: []},
    },
    economics_7d: {
      daily, complete, turnover: turnover * dates.length, margin, roi: linkedToArticle ? 149.57 : roi,
      roi_purchase_value: days * buyouts * 1000, margin_coverage: coverage,
      roi_coverage: buyouts ? coverage : {...coverage, complete: false, days: 0, dates: [], missing_dates: dates},
    },
    advertising: {
      period_from: dates[0], period_to: day, spend: periodSpend, coverage: adCoverage,
      spend_summary: {
        period: {start: dates[0], end: day}, amount: periodSpend, complete: linked, stale: false,
        missing_dates: [], partial_dates: adCoverage.partial_dates,
        days: dates.map(date => ({day: date, amount: date === day ? daySpend : spend,
          complete: linked, stale: false, breakdown: []})),
      },
    },
  }
}

export function tableMetric(product) {
  const {margin, roi, turnover, margin_coverage, roi_coverage, roi_purchase_value} = product.economics_7d
  const {spend, coverage} = product.advertising
  return {
    ...product,
    economics_7d: {margin, roi, turnover, margin_coverage, roi_coverage, roi_purchase_value},
    advertising: {spend, coverage},
  }
}
