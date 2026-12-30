import { useLocation } from 'react-router'
import { groups as ozonGroups } from '../ozon/table'
import { columnGroups, labels as yandexLabels, preferences, visibleGroups } from '../yandex-economics/columns'
import { readPreference } from '../preferences'
import { columnLabels, columnSettings, panelOptions, visibleColumnGroups, type Preferences } from './columnSettings'
import { EconomicsPage } from './EconomicsLayout'
import { presets } from './period'
import { ozonProductFilter, yandexProductFilter } from './productFilters'
import { ProductTable } from './ProductTable'
import type { TableColumn } from './tableModel'
import { Toolbar } from './Toolbar'

const ozonLabels = columnLabels(ozonGroups, column => String(column.id))
const kinds: Record<string, TableColumn['kind']> = {product: 'product', comments: 'comment'}

export function EconomicsLoading({marketplace, userId}: {marketplace: 'ozon' | 'yandex'; userId: number}) {
  const ozon = marketplace === 'ozon'
  const query = new URLSearchParams(useLocation().search)
  const preset = query.get('period_days') ?? '7'
  const normalizedPreset = !ozon && /^[+-]?\d+$/.test(preset.trim()) ? String(Number(preset)) : preset
  const period = query.has('date_from') || query.has('date_to') ? 'custom'
    : presets.includes(normalizedPreset) ? normalizedPreset : '7'
  const filter = ozon ? ozonProductFilter : yandexProductFilter
  const allStores = ozon ? 'all' : ''
  const prefs = ozon
    ? columnSettings(ozonGroups, ozonLabels, readPreference<Partial<Preferences>>(`checkstock.unit-economics-ozon.columns.${userId}`, {}))
    : preferences(`checkstock.unit-economics-yandex.columns.${userId}`)
  const groups = ozon
    ? visibleColumnGroups(ozonGroups, prefs).map(({group, ids}) => ({
      key: group.key, label: group.label, nested: group.columns.length > 1,
      columns: (ids ? ids.map(id => group.columns.find(column => String(column.id) === id)!) : group.columns)
        .map(({id, label, width}) => ({id: String(id), label, width, kind: kinds[group.key], disabled: true})),
    }))
    : visibleGroups(prefs).map(({key, label, columns, indices}) => ({
      key, label, nested: columns.length > 1,
      columns: indices.map(index => ({id: `${key}:${index}`, label: columns[index].label,
        width: columns[index].width, hyphenatedLabel: columns[index].hyphenatedLabel, kind: kinds[key], disabled: true})),
    }))
  const name = ozon ? 'Ozon' : 'Яндекс Маркет'
  return <EconomicsPage label={'Юнит-экономика ' + name} className={ozon ? 'is-ozon-preview' : 'is-yandex-economics'} hasDetail={false}>
    <Toolbar<(typeof filter.options)[number]> inert search="" onSearch={() => {}}
      store={allStores} stores={[]} allStores={allStores} onStore={() => {}}
      period={period} query={query} loading onApply={() => {}}
      filter={{ ...filter, value: filter.options[0].value, onChange: () => {} }}
      columns={{ groups: ozon ? ozonGroups : columnGroups, ...panelOptions(prefs, ozon ? ozonLabels : yandexLabels, () => {}, !ozon) }} />
    <ProductTable label={ozon ? 'Товары Ozon' : 'Товары Яндекс Маркета'} groups={groups} rows={[]}
      loading={'Загружаем юнит-экономику ' + name} page={1} size={20} scale={prefs.scale} tableScale={prefs.tableScale}
      product={(row: never) => row} read={() => ({})} onOpen={() => {}} onSort={() => {}}
      onSize={() => {}} onPage={() => {}} />
  </EconomicsPage>
}
