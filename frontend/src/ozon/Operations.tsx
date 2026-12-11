import { useEffect, useRef, useState } from 'react'
import type { Amount, Identity, Operation } from './api'
import { productUrl, url, write } from './api'
import { priceLabels } from './calculation'
import type { PriceField } from './api'
import { invalidateMetrics, useResource } from './store'
import { Failure, Shimmer } from './ui'
import { format, formatTime } from './format'

const pendingStates = ['checking', 'sending', 'verifying']
const stateLabels: Record<string, string> = {
  partial: 'Минимум изменён. Проверьте цену и подтвердите отдельную отправку.',
  prepared: 'Готово к подтверждению', blocked: 'Операция недоступна', checking: 'Проверяем', sending: 'Отправляем',
  verifying: 'Проверяем результат в Ozon', uncertain: 'Результат требует проверки', succeeded: 'Выполнено',
  rejected: 'Ozon отклонил операцию', changed: 'Данные Ozon изменились', expired: 'Подтверждение истекло',
  already_participating: 'Товар уже в акции', unchanged: 'Цена уже действует', failed: 'Операция завершилась с ошибкой',
}
const issueLabels: Record<string, string> = {
  minimum_first: 'Новый минимум выше текущей цены без акций.',
  incomplete: 'Ozon вернул неполные данные.', unavailable: 'Данные Ozon временно недоступны.',
  access_denied: 'Проверьте доступы кабинета Ozon.', min_price: 'Цена ниже допустимого минимума.',
  price_limit: 'Цена превышает предел акции.', stock_required: 'Укажите количество товара для акции.',
  stock_limit: 'Количество превышает доступный остаток.', changed: 'Повторите предпросмотр на актуальных данных.',
  write_uncertain: 'Проверьте фактический результат в Ozon.', verify_failed: 'Фактический результат пока не подтверждён.',
}

export function Operations({endpoint, product, draft, label, enabled, onApplied}: {
  endpoint: string; product: Identity; draft: object | null; label: string; enabled: boolean; onApplied: () => void
}) {
  const slot = endpoint.endsWith('/entry') ? 'entry-operations' : 'price-operations'
  const history = useResource<{items: Operation[]}>(slot, enabled ? productUrl(endpoint, product) : null)
  const [selection, setSelection] = useState<Operation | null>(null)
  const [preparedDraft, setPreparedDraft] = useState('')
  const [error, setError] = useState<Error | null>(null)
  const [busy, setBusy] = useState(false)
  const lock = useRef(false)
  const draftKey = draft ? JSON.stringify(draft) : ''
  const historyItems = history.data?.items ?? []
  const operation = selection ?? historyItems.find((item) => [...pendingStates, 'uncertain'].includes(item.state)) ?? historyItems[0]
  const operationId = operation?.id
  const observed = operationId ? history.data?.items.find((item) => item.id === operationId) : undefined
  const current = selection && observed && observed.updated_at > selection.updated_at ? observed : operation
  const currentState = current?.state
  const retry = history.retry
  const resultCallback = useRef(onApplied)
  useEffect(() => {resultCallback.current = onApplied}, [onApplied])

  useEffect(() => {
    if (!operationId || !currentState || !pendingStates.includes(currentState) || history.error) return
    const timer = window.setTimeout(() => void retry(), 2500)
    return () => window.clearTimeout(timer)
  }, [operationId, currentState, history.data, history.error, retry])

  const transition = useRef<{id: string | undefined; state: string | undefined} | null>(null)
  useEffect(() => {
    const prior = transition.current
    transition.current = {id: operationId, state: currentState}
    if (currentState === 'succeeded' && prior?.id === operationId && prior?.state !== 'succeeded') {
      invalidateMetrics()
      resultCallback.current()
    }
  }, [currentState, operationId])

  async function run(action: 'preview' | 'confirm' | 'check') {
    if (lock.current) return
    if (action === 'preview' ? !draft : !current) return
    if (action === 'confirm' && preparedDraft !== draftKey) return
    lock.current = true
    setBusy(true)
    setError(null)
    try {
      const next = action === 'preview'
        ? await write<Operation>(endpoint + '/preview', draft ?? undefined)
        : await write<Operation>(url(endpoint + '/' + current?.id + '/' + action, {store: product.store_slug}),
          action === 'confirm' ? {confirmed: true} : undefined)
      setSelection(next)
      if (action === 'preview') setPreparedDraft(draftKey)
      void history.retry()
    } catch (error) {
      setError(error as Error)
      if (action !== 'preview') void history.retry()
    } finally {
      lock.current = false
      setBusy(false)
    }
  }

  return <div className="ozon-operation">
    {draft && <button type="button" className="ue1c-primary-button" disabled={busy || pendingStates.includes(currentState ?? '') || currentState === 'uncertain'}
      onClick={() => void run('preview')}>{label}</button>}
    {(busy || (history.loading && !history.data)) && <Shimmer label="Получаем состояние операции" />}
    {error && <Failure error={error} />}
    {history.error && <Failure error={history.error} retry={history.retry} />}
    {current && <div className="ozon-preview">
      <strong>{stateLabels[current.state] ?? current.state}</strong>
      {current.reason && <p>{current.reason}</p>}
      {current.issue && <p>{issueLabels[current.issue] ?? current.issue}</p>}
      {current.price && <p>Цена акции · {format(current.price.amount)} {current.price.currency}</p>}
      {current.current_price && <p>Текущая цена · {format(current.current_price.amount, ' ₽')}</p>}
      {current.calculation && <OperationResult result={current.calculation.result} />}
      {current.warnings?.map((warning) => <p key={warning}>{issueLabels[warning] ?? warning}</p>)}
      {current.plan && <><p>Цена без акций · {format(current.plan.previous_price)} → {format(current.plan.price)} {current.plan.currency}</p>
        <dl className="ozon-price-save-limits">
          <dt>Минимальная цена</dt><dd>{current.plan.previous_min_price != null &&
            <>{format(current.plan.previous_min_price, ' ₽')} → </>}{format(current.plan.min_price, ' ₽')}</dd>
          <dt>Зачёркнутая цена</dt><dd>{format(current.plan.old_price, ' ₽')}</dd>
        </dl>
        {current.plan.prediction && <table className="ozon-detail-table"><thead><tr><th>Цена</th><th>Сейчас</th><th>Оценка</th></tr></thead>
          <tbody>{(Object.keys(priceLabels) as PriceField[]).map((field) => <tr key={field}>
            <th scope="row">{priceLabels[field]}</th><td>{format(current.plan?.previous_prices?.[field]?.amount, ' ₽')}</td>
            <td>{format(current.plan?.prediction?.[field], ' ₽')}</td>
          </tr>)}</tbody></table>}
        {current.plan.impacts.length > 0 && <ul>{current.plan.impacts.map((impact) => <li key={impact.action_id}>
          {impact.title} · {impact.expected_participation === null ? 'Участие не определено' : impact.expected_participation ? 'Участие ожидается' : 'Участие не ожидается'}</li>)}</ul>}</>}
      {current.state === 'prepared' && draft && preparedDraft === draftKey && <button type="button" className="ue1c-primary-button"
        disabled={busy} onClick={() => void run('confirm')}>Подтвердить отправку в Ozon</button>}
      {current.state === 'prepared' && preparedDraft !== draftKey && <p>Параметры изменились. Получите новый предпросмотр.</p>}
      {[...pendingStates, 'uncertain'].includes(current.state) && <button type="button" className="ue1c-ghost-button"
        disabled={busy} onClick={() => void run('check')}>Проверить состояние</button>}
    </div>}
    {!!history.data?.items.length && <details><summary>История операций</summary>
      <ul>{history.data.items.map((item) => <li key={item.id}><button type="button" className="ue1c-ghost-button" disabled={busy}
        onClick={() => {setSelection(item); setPreparedDraft('')}}>{formatTime(item.updated_at)} · {stateLabels[item.state] ?? item.state}</button></li>)}</ul>
    </details>}
  </div>
}

export function OperationResult({result}: {result: {margin: Amount | null; roi: Amount | null}}) {
  return <p>Маржа · <strong>{format(result.margin, ' ₽')}</strong> · ROI · <strong>{format(result.roi, '%')}</strong></p>
}
