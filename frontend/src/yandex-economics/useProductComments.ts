import { useEffect, useMemo, useRef, useState } from 'react'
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

export function useProductComments() {
  const { state, retry } = useYandexResource<{ comments: ProductComment[] }>(commentsPath)
  const loaded = state.status === 'ready' ? state.data.comments : undefined
  const original = useMemo(() => new Map(loaded?.map(comment => [productKey(comment), comment.text])), [loaded])
  const [saved, setSaved] = useState<Record<string, string>>({})
  const [drafts, setDrafts] = useState<Record<string, Draft>>({})
  const writes = useRef(new Map<string, AbortController>())
  useEffect(() => {
    const active = writes.current
    return () => active.forEach(controller => controller.abort())
  }, [])

  function text(key: string) {
    return saved[key] ?? original.get(key) ?? ''
  }

  function clearDraft(key: string) {
    setDrafts(current => {
      const next = { ...current }
      delete next[key]
      return next
    })
  }

  async function save(row: Product, draft: Draft) {
    if (writes.current.has(row.key)) return
    const value = normalize(draft.value)
    if (value === text(row.key)) {
      clearDraft(row.key)
      return
    }

    const controller = new AbortController()
    writes.current.set(row.key, controller)
    setDrafts(current => ({ ...current, [row.key]: { value, pending: true } }))
    try {
      const result = await writeComment({ store_slug: row.storeSlug, article: row.article, text: value }, controller.signal)
      if (!controller.signal.aborted) {
        setSaved(current => ({ ...current, [row.key]: result.text }))
        clearDraft(row.key)
      }
    } catch (error) {
      if (!controller.signal.aborted) {
        setDrafts(current => ({ ...current, [row.key]: {
          value, error: commentError(error, 'Не удалось сохранить комментарий.'),
        } }))
      }
    } finally {
      writes.current.delete(row.key)
    }
  }

  function field(row: Product): CommentState {
    const label = 'Комментарий к товару ' + row.title
    if (!loaded) return { label, value: '', loading: state.status === 'loading' }
    const draft = drafts[row.key]
    return {
      label, value: draft?.value ?? text(row.key), pending: draft?.pending, error: draft?.error,
      saved: !draft && Object.hasOwn(saved, row.key), blurOnEnter: true,
      onChange: value => setDrafts(current => ({ ...current, [row.key]: { value } })),
      onBlur() {
        if (draft && !draft.pending && !draft.error) void save(row, draft)
      },
      onRetry: draft?.error ? () => { void save(row, draft) } : undefined,
    }
  }

  return { ready: !!loaded, text, field, retry,
    error: state.status === 'error' ? commentError(state.error, 'Проверьте подключение и попробуйте ещё раз.') : undefined }
}
