/* oxlint-disable react/only-export-components -- Test helpers share this fixture with a navigation probe. */
import { act, render, screen, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation, useNavigate } from 'react-router'
import { vi } from 'vitest'
import { BackgroundProcesses } from '../../src/BackgroundProcesses'
import YandexEconomics from '../../src/yandex-economics/YandexEconomics'
import type { AddressedCalculation, Calculation } from '../../src/yandex-economics/api'
import { requestPath } from './request-path'

export const page = '/sales/unit-economics-1c/yandex-market'
export const base = '/static/checkstock-ui/api/v2' + page
export const commentsPath = '/static/checkstock-ui/api/unit-economics-1c/product-comments/YANDEX%20MARKET'
export const contextPath = '/static/checkstock-ui/api/ui/context'
export const calculationPath = base + '/calculations'
export const catalogPath = '/static/checkstock-ui/api/v2/marketplaces/yandex-market/products'
export const turnoverPath = '/static/checkstock-ui/api/v2/marketplaces/yandex-market/turnover'
export const article = 'Тест / A+B'
export const a = { store_slug: 's', article }
export const b = { store_slug: 't', article }
export const inbound = { store_slug: 's', article: 'INBOUND-ONLY' }
export const aName = 'Маяк с длинным названием для проверки закреплённой колонки'
export const bName = 'Фонарь'
export const inboundName = 'Лампа из поставки'
export const missingName = 'Товар без активности'
const inactive = { store_slug: 's', article: 'NO-ACTIVITY' }
export const products = [
  { ...b, name: bName, is_new: false, barcode: '2000000000012' },
  { ...inactive, name: missingName }, { ...a, name: aName, is_new: true, barcode: '2000000000005', mp_product_id: '12345', mp_sku: '67890' },
]
export const stock = [
  { ...inbound, name: inboundName, barcode: '2000000000043', sellable: null, inbound: 5, inbound_partial: true },
  { ...a, sellable: 9, total: 20, inbound: 0 }, { ...b, sellable: 0, total: 0, inbound: 0 },
]
export const calculations: Calculation[] = [
  { ...a, current_economics: { margin: -125.5, roi: -25.1 }, economics_7d: { margin: -30 }, price: { with_spp: 870 } },
  { ...b, current_economics: { margin: 40 }, economics_7d: { margin: 40 } },
  inbound,
]
export const stores = [
  { slug: 's', name: 'Кабинет S', marketplaces: ['YANDEX MARKET'] },
  { slug: 't', name: 'Кабинет T', marketplaces: ['YANDEX MARKET'] },
  { slug: 'u', name: 'Пустой кабинет U', marketplaces: ['YANDEX MARKET'] },
  { slug: 'other', name: 'Кабинет WB', marketplaces: ['WB'] },
]
export const detail = (purchase = 500) => ({
  scheme: 'FBY' as const, values: { purchase_price: purchase }, calculator_values: { purchase_price: purchase },
  calculator_result: { margin: -125.5, roi: -25.1 },
  history: [{ day: '2026-10-03', orders_count: 4, expected_buyouts: 2, advertising_spend: 10, profit: 20 }],
})

export function calculated(items: (Calculation | AddressedCalculation)[], params = new URLSearchParams()) {
  return Response.json({
    ok: true, calculations: items, period_days: params.has('date_from') ? 3 : Number(params.get('period_days') ?? 7),
    period_mode: params.has('date_from') ? 'custom' : 'preset',
    period_from: params.get('date_from') ?? '2026-09-27',
    period_to: params.get('date_to') ?? '2026-10-03',
  })
}

export function turnovers(items: Calculation[], params = new URLSearchParams()) {
  return Response.json({
    ok: true, marketplace: 'yandex-market', turnovers: items.map(item => ({
      store_slug: item.store_slug, product_key: item.article, turnover: item.economics_7d?.turnover ?? null,
      turnover_coverage: item.economics_7d?.turnover_coverage ?? null,
    })), period_days: params.has('date_from') ? 3 : Number(params.get('period_days') ?? 7),
    period_mode: params.has('date_from') ? 'custom' : 'preset',
    period_from: params.get('date_from') ?? '2026-09-27', period_to: params.get('date_to') ?? '2026-10-03',
  })
}

export function pending() {
  let resolve!: (value: Response) => void
  const response = new Promise<Response>(finish => { resolve = finish })
  return { response, finish: (value: Response) => act(async () => resolve(value)) }
}

export function network(override?: (url: URL, options?: RequestInit) => Response | Promise<Response> | undefined) {
  const fetchMock = vi.fn(async (path: string, options?: RequestInit): Promise<Response> => {
    const url = new URL(path, 'https://ui.example.test')
    const response = override?.(url, options)
    if (response) return response
    if (url.pathname === commentsPath && (!options?.method || options.method === 'GET')) return Response.json({ comments: [] })
    if (url.pathname === catalogPath) return Response.json({ ok: true, products })
    if (url.pathname === turnoverPath) return turnovers(calculations, url.searchParams)
    if (url.pathname === base + '/stock') return Response.json({ ok: true, stock })
    if (url.pathname === contextPath) return Response.json({ ok: true, stores })
    if (url.pathname === calculationPath) {
      if (!url.searchParams.has('article')) return calculated(calculations, url.searchParams)
      const item = calculations.find(row => row.article === url.searchParams.get('article') &&
        row.store_slug === url.searchParams.get('store'))
      if (item) return calculated([{ ...item, ym_economics: detail(item.store_slug === 't' ? 800 : 500) }], url.searchParams)
    }
    throw new Error('Unexpected request ' + path)
  })
  vi.stubGlobal('fetch', (input: string, options?: RequestInit) => fetchMock(requestPath(input), options))
  return fetchMock
}

export function Navigation() {
  const location = useLocation()
  const navigate = useNavigate()
  return <>
    <div aria-label="Текущий адрес">{location.pathname + location.search + location.hash}</div>
    <button type="button" onClick={() => navigate(-1)}>Назад</button>
    <button type="button" onClick={() => navigate(1)}>Вперёд</button>
    <button type="button" onClick={() => navigate('/other')}>Другой раздел</button>
    <button type="button" onClick={() => navigate(page + '?date_from=2026-10-01&date_to=2026-10-03')}>К диапазону октября</button>
  </>
}

export function open(target = page) {
  const view = (userId: number) => <MemoryRouter initialEntries={[target]}>
    <BackgroundProcesses key={userId}>
      <Routes><Route path={page} element={<YandexEconomics />} /><Route path="/other" element={<h1>Другой раздел</h1>} /></Routes>
      <Navigation />
    </BackgroundProcesses>
  </MemoryRouter>
  const result = render(view(1))
  return { switchUser: (id: number) => result.rerender(view(id)) }
}

export async function openCard(name = aName) {
  const button = await screen.findByRole('button', { name })
  await act(async () => button.click())
  return button
}

export function cell(rowName: string, label: string, exact = true) {
  const table = within(screen.getByRole('table', { name: 'Товары Яндекс Маркета' }))
  const columns = table.getByRole('row', { name: /Доставлено, шт\./ })
  const headers = within(columns).getAllByRole('columnheader')
  const index = headers.indexOf(within(columns).getByRole('columnheader', { name: label, exact })) + 3
  return (table.getByRole('row', { name: new RegExp(rowName) }) as HTMLTableRowElement).cells[index]?.textContent
}


