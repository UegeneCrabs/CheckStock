import { useEffect, useRef, useState } from 'react'

export function useColumnSizing(scale: number, preferenceKey?: string) {
  const cookieKey = preferenceKey && preferenceKey + '.comment-width'
  const [extra, setExtra] = useState(() => {
    if (!cookieKey) return 0
    const prefix = cookieKey + '='
    const cookie = document.cookie.split(/;\s*/).find(value => value.startsWith(prefix))
    const width = Number(cookie?.slice(prefix.length))
    return Number.isFinite(width) && width >= 0 ? width : 0
  })
  const savedExtra = useRef(extra)
  useEffect(() => {
    if (!cookieKey || extra === savedExtra.current) return
    const secure = location.protocol === 'https:' ? '; Secure' : ''
    document.cookie = `${cookieKey}=${extra}; Max-Age=31536000; Path=/; SameSite=Lax${secure}`
    savedExtra.current = extra
  }, [cookieKey, extra])

  return (width: number, comment: boolean) => ({
    width: width * Math.max(1, scale / 100) + (comment ? extra : 0),
    resize: comment ? (delta: number) => setExtra(value => Math.max(0, value + delta)) : undefined,
  })
}

export type Layout = { order: string[]; hidden: string[] }
export type Preferences = Layout & { details: Record<string, Layout>; scale: number; tableScale: number; calculatorScale: number }

function layout(keys: string[], saved?: Partial<Layout>): Layout {
  const valid = (values?: string[]) => Array.isArray(values)
    ? values.filter(value => value !== 'product' && keys.includes(value)) : []
  return { order: [...new Set([...valid(saved?.order), ...keys])], hidden: [...new Set(valid(saved?.hidden))] }
}

type Labels = Record<string, [string, string][]>

export function columnLabels<Column extends { label: string }>(
  groups: readonly { key: string; columns: readonly Column[] }[],
  id: (column: Column, index: number, groupKey: string) => string,
): Labels {
  return Object.fromEntries(groups.filter(group => group.columns.length > 1)
    .map(({ key, columns }) => [key, columns.map((column, index) => [id(column, index, key), column.label])]))
}

function visibleKeys({ order, hidden }: Layout) {
  return order.filter(key => !hidden.includes(key))
}

export function visibleColumnGroups<Group extends { key: string }>(groups: readonly Group[], prefs: Preferences) {
  return visibleKeys(prefs).flatMap(key => {
    const group = groups.find(group => group.key === key)
    const detail = prefs.details[key]
    const ids = detail ? visibleKeys(detail) : undefined
    return group && ids?.length !== 0 ? [{ group, ids }] : []
  })
}

export function columnSettings(columnGroups: readonly {key: string}[], labels: Labels, saved: Partial<Preferences>): Preferences {
  const groups = layout(columnGroups.slice(1).map(group => group.key), saved)
  const details = Object.fromEntries(Object.entries(labels).map(([key, names]) =>
    [key, layout(names.map(([id]) => id), saved.details?.[key])]))
  const validScale = (value?: number) =>
    typeof value === 'number' && value >= 50 && value <= 200 && value % 10 === 0 ? value : 100
  return { order: ['product', ...groups.order], hidden: groups.hidden, details,
    scale: validScale(saved.scale), tableScale: validScale(saved.tableScale),
    calculatorScale: validScale(saved.calculatorScale) }
}

function panelDetails(prefs: Preferences, labels: Labels) {
  return Object.fromEntries(Object.entries(prefs.details).map(([key, settings]) =>
    [key, { ...settings, labels: Object.fromEntries(labels[key]) }]))
}

export function panelOptions(prefs: Preferences, labels: Labels, saveColumns: (next: Preferences) => void,
  withCalculatorScale = false) {
  function changeDetail(key: string, detail: Layout) {
    const hidden = new Set(prefs.hidden)
    if (detail.hidden.length === detail.order.length) hidden.add(key)
    else if (detail.hidden.length < prefs.details[key].hidden.length) hidden.delete(key)
    saveColumns({ ...prefs, hidden: [...hidden], details: { ...prefs.details, [key]: detail } })
  }

  function changeGroups(layout: Layout) {
    const details = { ...prefs.details }
    for (const [key, detail] of Object.entries(details)) {
      if (!layout.hidden.includes(key) && detail.hidden.length === detail.order.length) {
        details[key] = { ...detail, hidden: [] }
      }
    }
    saveColumns({ ...prefs, ...layout, details })
  }

  return {
    order: prefs.order, hidden: prefs.hidden, onChange: changeGroups,
    details: panelDetails(prefs, labels), onDetailChange: changeDetail,
    scale: prefs.scale, onScaleChange: (scale: number) => saveColumns({ ...prefs, scale }),
    tableScale: prefs.tableScale, onTableScaleChange: (tableScale: number) => saveColumns({ ...prefs, tableScale }),
    ...(withCalculatorScale && {
      calculatorScale: prefs.calculatorScale,
      onCalculatorScaleChange: (calculatorScale: number) => saveColumns({ ...prefs, calculatorScale }),
    }),
  }
}
