export const analyzerName = 'Термокружка QA'

export function analyzerData(weekStart: string) {
  const week = Array.from({ length: 7 }, (_, index) =>
    new Date(Date.parse(weekStart) + index * 86400000).toISOString().slice(0, 10))
  const previous = week.map((day) => new Date(Date.parse(day) - 7 * 86400000).toISOString().slice(0, 10))
  return {
    ok: true, rows: [{
      id: 'test-ozon:QA / 16', store_slug: 'test-ozon', marketplace: 'OZON',
      metric_key: 'QA / 16', metricIdentity: 'fullArticle', project: 'Тестовый Ozon',
      article: 'QA / 16', name: analyzerName, barcode: '46010001', barcodes: ['46010001'],
      notes: week.map(() => []), noteHistory: [], impressions: [], clicks: [], ctr: [], carts: [],
      carts_provisional: [], carts_source_days: [], week: [1, 0, null, null, null, null, null],
      fact: 1000, forecast: 1500, stock: 12, field_issues: [], quality: {}, coverage: {}, weights: {}, updated: {},
    }],
    week, traffic_days: week.slice(0, 4), today: week[2], anchor: week[2],
    period_from: week[0], period_to: week[6], previous_from: previous[0], previous_to: previous[6],
    stockPreviousFrom: previous[0], stockPreviousTo: previous[6], turnover_day: week[2],
    coefficient_hour: 12, coefficient_valid_until: '2099-12-16T13:00:00+03:00',
    loaded_at: week[2] + 'T12:00:00+03:00',
  }
}
