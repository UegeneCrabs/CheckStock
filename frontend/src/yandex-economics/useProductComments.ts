import { useMemo, useState } from 'react'
import { createStore, useStore } from 'zustand'
import { defineBackgroundProcess } from '../background'
import type { CommentState } from '../unit-economics/tableModel'
import { commentsPath, productKey, useYandexResource, writeComment, type ProductComment } from './api'
import type { Product } from './products'

type Draft = { value: string; pending?: boolean; error?: Error }

function normalize(text: string) {
  return text.replace(/\r\n?/g, '\n').trim()
}

function commentError(error: unknown, fallback: string) {
  return error instanceof Error && !(error instanceof TypeError) ? error : new Error(fallback)
}

type CommentChanges = {
  drafts: Record<string, Draft>
  saved: Record<string, { value: string; revision: number }>
  revision: number
}

const useCommentProcess = defineBackgroundProcess(session => {
  const store = createStore<CommentChanges>(() => ({ drafts: {}, saved: {}, revision: 0 }))

  function update(key: string, draft?: Draft) {
    const drafts = { ...store.getState().drafts }
    if (draft) drafts[key] = draft
    else delete drafts[key]
    store.setState({ drafts })
  }

  async function save(row: Product, confirmed: string, retry = false) {
    const draft = store.getState().drafts[row.key]
    if (!draft || draft.pending || (draft.error && !retry)) return
    const value = normalize(draft.value)
    if (value === confirmed) {
      update(row.key)
      return
    }

    const controller = new AbortController()
    session.active.add(controller)
    update(row.key, { value, pending: true })
    try {
      const result = await writeComment({ store_slug: row.storeSlug, article: row.article, text: value }, controller.signal)
      if (controller.signal.aborted) return
      store.setState(current => {
        const revision = current.revision + 1
        const saved = { ...current.saved, [row.key]: { value: result.text, revision } }
        const drafts = { ...current.drafts }
        delete drafts[row.key]
        return { saved, drafts, revision }
      })
      session.notify('Комментарий сохранён')
    } catch (error) {
      if (controller.signal.aborted) return
      update(row.key, { value, error: commentError(error, 'Не удалось сохранить комментарий.') })
      session.notify('Не удалось сохранить комментарий. Повторите запись в таблице Яндекс Маркета.')
    } finally {
      session.active.delete(controller)
    }
  }

  return { store, update, save }
})

export function useProductComments() {
  const process = useCommentProcess()
  const { drafts, saved } = useStore(process.store)
  // Записи после начала чтения имеют приоритет над его снимком.
  const [readRevision] = useState(() => process.store.getState().revision)
  const { state, retry } = useYandexResource<{ comments: ProductComment[] }>(commentsPath)
  const loaded = state.status === 'ready' ? state.data.comments : undefined
  const original = useMemo(() => new Map(loaded?.map(comment => [productKey(comment), comment.text])), [loaded])

  function text(key: string) {
    const change = saved[key]
    return change && change.revision > readRevision ? change.value : original.get(key) ?? ''
  }

  function field(row: Product): CommentState {
    const label = 'Комментарий к товару ' + row.title
    if (!loaded) return { label, value: '', loading: state.status === 'loading' }
    const draft = drafts[row.key]
    return {
      label, value: draft?.value ?? text(row.key), pending: draft?.pending, error: draft?.error,
      blurOnEnter: true,
      onChange: value => process.update(row.key, { value }),
      onBlur: () => { void process.save(row, text(row.key)) },
      onRetry: draft?.error ? () => { void process.save(row, text(row.key), true) } : undefined,
    }
  }

  return { ready: !!loaded, loading: state.status === 'loading', text, field, retry,
    error: state.status === 'error' ? commentError(state.error, 'Проверьте подключение и попробуйте ещё раз.') : undefined }
}
