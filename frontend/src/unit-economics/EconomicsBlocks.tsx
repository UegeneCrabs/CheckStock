import { useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import { Icon } from '../layout/Icon'
import type { useEconomicsBlocks } from './useEconomicsBlocks'
import './blocks.css'

type Content = {
  title: string
  className?: string
  tools?: ReactNode
  body: ReactNode
}

type BlockListProps<Id extends string> = ReturnType<typeof useEconomicsBlocks<Id>> & {
  prefix: string
  content: Partial<Record<Id, Content>>
}

export function EconomicsBlockList<Id extends string>({ order, open, toggle, move, prefix, content }: BlockListProps<Id>) {
  const [target, setTarget] = useState<Id>()
  const dragging = useRef<Id | null>(null)
  const moved = useRef<Id | null>(null)

  function reorder(id: Id, to: Id) {
    if (id === to) return
    moved.current = id
    move(id, to)
  }

  useLayoutEffect(() => {
    if (!moved.current) return
    const title = document.getElementById(prefix + 'title-' + moved.current)
    title?.focus({ preventScroll: true })
    title?.scrollIntoView({ block: 'nearest' })
    moved.current = null
  }, [order, prefix])

  const visible = order.filter(id => content[id])
  return <div className="ym-blocks" hidden={!visible.length}>
    {visible.map((id, index) => {
      const { title, className = '', tools, body } = content[id]!
      return <section key={id} data-block={id}
        className={'ue1c-calculator ym-block ' + className + (target === id ? ' is-target' : '')}
        aria-labelledby={prefix + 'title-' + id}
        onDragOver={event => {
          if (!dragging.current) return
          event.preventDefault()
          setTarget(dragging.current === id ? undefined : id)
        }}
        onDrop={event => {
          if (!dragging.current) return
          event.preventDefault()
          reorder(dragging.current, id)
          dragging.current = null
          setTarget(undefined)
        }}>
        <header className="ym-block-head">
          <span className="ym-grip" title={'Перетащить · ' + title} draggable
            onDragStart={event => {
              dragging.current = id
              event.dataTransfer.effectAllowed = 'move'
              event.dataTransfer.setData('text/plain', title)
            }}
            onDragEnd={() => {
              dragging.current = null
              setTarget(undefined)
            }}>
            <Icon name="grip" className="ym-icon" />
          </span>
          <h3><button type="button" id={prefix + 'title-' + id} aria-expanded={open[id]} aria-controls={prefix + 'body-' + id}
            onClick={() => toggle(id)}>
            <Icon name={open[id] ? 'expand' : 'chevron'} className="ym-icon" />
            <span title={title}>{title}</span>
          </button></h3>
          {open[id] && tools}
          <button type="button" aria-label={'Выше · ' + title} title="Переместить выше"
            disabled={index === 0} onClick={() => reorder(id, visible[index - 1])}>
            <Icon name="sortUp" className="ym-icon" />
          </button>
          <button type="button" aria-label={'Ниже · ' + title} title="Переместить ниже"
            disabled={index === visible.length - 1} onClick={() => reorder(id, visible[index + 1])}>
            <Icon name="sortDown" className="ym-icon" />
          </button>
        </header>
        <div id={prefix + 'body-' + id} hidden={!open[id]}>
          {body}
        </div>
      </section>
    })}
  </div>
}
