const period = {day: '2026-12-14', start: '2026-11-14', end: '2026-12-13'}
const price = {amount: '1000', currency: 'RUB', state: 'known'}
const average = {period, expenses: '30.868', expected_units: '2.5'}

export const card = {
  id: 'AX', name: 'Товар X', article: 'X', store_slug: 'A', store_name: 'A',
  barcode: null, image_url: null, mp_sku: null, mp_product_id: null, stock_paused: false,
}

function detail(source) {
  const fact = source === 'legacy'
  const estimated = source === 'average'
  const issues = estimated ? ['storage_estimated'] : []
  return {
    ...card, stock: {total: 1}, details: {purchase_cost: 400, fulfillment_cost: 50},
    price: {seller_price: price, black_price: price, green_price: price, base_price: price},
    commission: {amount: '100', percent: '10'}, logistics: {snapshot: {actual_per_unit: '100', period}},
    storage: {
      snapshot: {period, expenses: fact ? '12' : '0', per_unit: fact ? '6' : null},
      ...(!fact && {fbs_only_zero: !estimated}),
    },
    new_product_costs: estimated ? {logistics: null, storage: average} : null,
    current_economics: {
      margin: estimated ? 317.65 : fact ? 324 : 330,
      calculation: {inputs: {storage_amount: estimated ? '12.35' : fact ? '6' : '0'}, issues, missing: []},
    },
    economics_7d: {daily: [{day: '2026-12-19', missing: [], issues}]},
  }
}

export const week = {
  1: {margin_rub: 635.30, margin_percent: 31.77, storage_estimated: true, logistics_estimated: false, partial_fields: ['margin']},
  0: {margin_rub: 660, margin_percent: 33, storage_estimated: false, logistics_estimated: true},
}
export const fortnight = {
  10: {margin_rub: 635.30, margin_percent: 31.77, storage_estimated: true, logistics_estimated: true},
  9: {margin_rub: null, margin_percent: null},
  8: {margin_rub: 650, margin_percent: 32.5, stale_fields: ['margin'], storage_estimated: false, logistics_estimated: false},
}
export const month = {
  29: {margin_rub: 660, margin_percent: 33, storage_estimated: true},
  28: {margin_rub: -40, margin_percent: null, storage_estimated: false},
}
export const legacy = {0: {margin_rub: 648, margin_percent: 32.4, logistics_estimated: true}}

export const date = back => new Date(Date.UTC(2026, 11, 20 - back)).toISOString().slice(0, 10)

function history(count, points) {
  const days = Array.from({length: count + 7}, (_, i) => {
    const back = count + 6 - i
    return {date: date(back), partial_fields: [], stale_fields: [], orders_count: 4, margin_percent: 20,
      margin_rub: back >= count ? 900 : 400, ...points[back]}
  })
  return {period_from: date(count - 1), period_to: date(0), today: date(0), days}
}

export function storageApi(source = 'fbs', points = week) {
  const product = detail(source)
  const calculations = [], unexpected = []
  async function fetch(path, options = {}) {
    const url = new URL(path, 'http://localhost')
    const action = url.pathname.split('/ozon')[1]
    if (action === '') return Response.json({product})
    if (action === '/history/settings') {
      return Response.json({days: 14, visible: ['orders_count', 'margin_percent', 'margin_rub']})
    }
    if (action === '/history') return Response.json(history(Number(url.searchParams.get('days')), points))
    if (action === '/reports/target-price') return Response.json({ok: true, rows: []})
    if (action === '/category') return Response.json({tariff_id: null})
    if (action === '/tariffs') return Response.json({items: []})
    if (action !== '/prices/calculate' && action !== '/calculator/calculate') {
      unexpected.push(path)
      return new Response(null, {status: 404})
    }
    const body = JSON.parse(options.body)
    const result = {...body.values}
    for (const edit of body.edits) {
      result[edit.field] = edit.value
      if (edit.field === 'storage_amount') result.storage_manual = edit.value !== null
    }
    if (action === '/prices/calculate') return Response.json(result)
    calculations.push(body)
    if (result.storage_amount === '15') return Response.json({detail: 'invalid'}, {status: 422})
    if (!result.storage_manual) {
      if (result.storage_fbs_only_zero) result.storage_amount = '0'
      else if (result.new_product_costs?.storage) result.storage_amount = '12.35'
    }
    if (source === 'legacy') delete result.storage_fbs_only_zero
    const margin = result.storage_amount == null ? null : result.seller_price - result.purchase - 270 - result.storage_amount
    return Response.json({...result, result: {margin, missing: margin == null ? ['storage_amount'] : []}})
  }
  return {product, calculations, unexpected, fetch}
}
