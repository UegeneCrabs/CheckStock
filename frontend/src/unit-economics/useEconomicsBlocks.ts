import { useState } from 'react'
import { readPreference, savePreference } from '../preferences'

export function useEconomicsBlocks<Id extends string>(
  ids: readonly Id[], initialOpen: Record<Id, boolean>, orderKey: string,
) {
  const [order, setOrder] = useState<readonly Id[]>(() => {
    const saved = readPreference<unknown>(orderKey, null)
    return Array.isArray(saved) && saved.length === ids.length && ids.every(id => saved.includes(id))
      ? saved : ids
  })
  const [open, setOpen] = useState(initialOpen)

  function toggle(id: Id) {
    setOpen(previous => ({ ...previous, [id]: !previous[id] }))
  }

  function move(id: Id, to: Id) {
    if (id === to) return
    const next = [...order]
    next.splice(order.indexOf(id), 1)
    next.splice(order.indexOf(to), 0, id)
    setOrder(next)
    savePreference(orderKey, next)
  }

  return { order, open, toggle, move }
}
