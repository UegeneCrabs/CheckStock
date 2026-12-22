import { useEffect, useRef, useState } from 'react'
import type { Amount, Identity, Operation, OperationHistory, PriceField } from './api'
import { ApiError, productKey, productUrl, url, write } from './api'
import { priceLabels } from './calculation'
import { invalidateMetrics, useResource } from './store'
import { Failure, Shimmer } from './ui'
import { format, formatTime } from './format'

const pendingStates = ['checking', 'sending', 'verifying']
const stateLabels: Record<string, string> = {
  closed_unconfirmed: 'Результат не подтверждён. Блокировка снята. Сверьте цену в Ozon перед новой отправкой.',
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

const busyMessage = 'Для товара уже выполняется изменение цены. Проверьте журнал изменений.'
const checkableStates = [...pendingStates, 'uncertain']
const pollMs = 2500
const maxPricePolls = 12
const legacyDeadlineMs = 15 * 60 * 1000

function operationIssue({state, issue}: Operation, price: boolean) {
  if (!issue || (price && state === 'closed_unconfirmed')) return null
  if (price && issue === 'interrupted') return 'Проверка прервана. Получите новый предпросмотр.'
  if (price && issue === 'rejected') return state === 'rejected' ? null : 'Ozon отклонил изменение цены.'
  return issueLabels[issue] ?? issue
}

function priceDeadline(item: Operation) {
  if (item.verification_deadline_at) return Date.parse(item.verification_deadline_at)
  if (item.state === 'checking') return Date.parse(item.expires_at ?? '')
  const sent = [item.sent_at, item.price_sent_at].map((at) => Date.parse(at ?? '')).filter(Number.isFinite)
  return sent.length ? Math.min(...sent) + legacyDeadlineMs : NaN
}

function priceDelay(remaining: number, attempts: number, failed: boolean) {
  if (failed || attempts >= maxPricePolls) return remaining
  return Number.isFinite(remaining) ? Math.min(pollMs, remaining) : pollMs
}

interface OperationsProps {
  endpoint: string; product: Identity; draft: object | null; label: string; enabled: boolean; onApplied: () => void
  onMinimumConfirmed?: (amount: Amount) => void
}

export function Operations(props: OperationsProps) {
  return <OperationPanel key={props.endpoint.endsWith('/prices') ? productKey(props.product) : 'entry'} {...props} />
}

function OperationPanel({endpoint, product, draft, label, enabled, onApplied, onMinimumConfirmed}: OperationsProps) {
  const price = endpoint.endsWith('/prices')
  const slot = price ? 'price-operations' : 'entry-operations'
  const history = useResource<OperationHistory>(slot, enabled ? productUrl(endpoint, product) : null, 0, price)
  const inProgress = price ? history.data?.price_change_in_progress : undefined
  const [selection, setSelection] = useState<Operation | null>(null)
  const [preparedDraft, setPreparedDraft] = useState('')
  const [error, setError] = useState<Error | null>(null)
  const [busy, setBusy] = useState(false)
  const lock = useRef(false)
  const draftKey = draft ? JSON.stringify(draft) : ''
  const historyItems = history.data?.items ?? []
  const active = inProgress === false ? undefined : historyItems.find((item) => checkableStates.includes(item.state))
  const operation = selection ?? active ?? historyItems[0]
  const operationId = operation?.id
  const observed = operationId ? history.data?.items.find((item) => item.id === operationId) : undefined
  const current = selection && observed && observed.updated_at > selection.updated_at ? observed : operation
  const currentState = current?.state
  const issue = current && operationIssue(current, price)
  const retry = history.retry
  const resultCallback = useRef(onApplied)
  useEffect(() => {resultCallback.current = onApplied}, [onApplied])

  const monitored = price && active && active.id !== current?.id ? active : current
  const monitorId = monitored?.id
  const monitorState = monitored?.state
  const deadline = price && monitored ? priceDeadline(monitored) : NaN
  const polling = useRef({id: '', attempts: 0})
  useEffect(() => {
    if (!monitorId || !monitorState) return
    if (price) {
      if (history.loading || inProgress === false || !checkableStates.includes(monitorState)) return
    } else if (history.error || !pendingStates.includes(monitorState)) return
    if (polling.current.id !== monitorId) polling.current = {id: monitorId, attempts: 0}
    const delay = price ? priceDelay(deadline - Date.now(), polling.current.attempts, !!history.error) : pollMs
    if (!(delay > 0)) return
    const timer = window.setTimeout(() => {
      polling.current.attempts++
      void retry()
    }, delay)
    return () => window.clearTimeout(timer)
  }, [monitorId, monitorState, price, deadline, inProgress, history.data, history.error, history.loading, retry])

  const transition = useRef<{id: string | undefined; state: string | undefined} | null>(null)
  const confirmedMinimum = current?.minimum_verified_at ? current.plan?.min_price : undefined
  useEffect(() => {
    const prior = transition.current
    transition.current = {id: operationId, state: currentState}
    if (prior?.id !== operationId || prior?.state === currentState) return
    if (currentState === 'succeeded') {
      invalidateMetrics()
      resultCallback.current()
    } else if (currentState === 'partial' && confirmedMinimum != null) {
      onMinimumConfirmed?.(confirmedMinimum)
    }
  }, [currentState, operationId, confirmedMinimum, onMinimumConfirmed])

  async function run(action: 'preview' | 'confirm' | 'check') {
    if (lock.current) return
    if (action === 'preview' ? !draft : !current) return
    if (action === 'confirm' && (preparedDraft !== draftKey || (price && inProgress))) return
    if (price && action !== 'check') setPreparedDraft('')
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
      const conflict = price && error instanceof ApiError && error.status === 409
      const occupied = conflict && ['settings_conflict', 'ozon_price_change_in_progress'].includes(error.code)
      setError(occupied ? new Error(busyMessage) : error as Error)
      if (conflict || action !== 'preview') void history.retry()
    } finally {
      lock.current = false
      setBusy(false)
    }
  }

  return <div className="ozon-operation">
    {draft && <button type="button" className="ue1c-primary-button" disabled={busy || (!price && checkableStates.includes(currentState ?? ''))}
      onClick={() => void run('preview')}>{label}</button>}
    {(busy || (history.loading && !history.data)) && <Shimmer label="Получаем состояние операции" />}
    {inProgress && error?.message !== busyMessage && <p role="status">{busyMessage}</p>}
    {error && <Failure error={error} />}
    {history.error && <Failure error={history.error} retry={history.retry} />}
    {current && <div className="ozon-preview">
      <strong>{stateLabels[current.state] ?? current.state}</strong>
      {current.reason && <p>{current.reason}</p>}
      {price && current.minimum_verified_at && <p>Минимум подтверждён · {format(current.plan?.min_price, ' ₽')}</p>}
      {issue && <p>{issue}</p>}
      {price && current.errors?.map(({message, code}, index) => <p key={index}>{message || code}</p>)}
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
        {current.plan.promotions_skipped ? <p role="status">
          Участие в акциях не проверялось. Заморозка участия или карантин могут помешать изменению цены.
        </p> : current.plan.impacts.length > 0 && <ul>{current.plan.impacts.map((impact) => <li key={impact.action_id}>
          {impact.title} · {impact.expected_participation === null ? 'Участие не определено' : impact.expected_participation ? 'Участие ожидается' : 'Участие не ожидается'}</li>)}</ul>}</>}
      {current.state === 'prepared' && !inProgress && draft && preparedDraft === draftKey && <button type="button" className="ue1c-primary-button"
        disabled={busy} onClick={() => void run('confirm')}>Подтвердить отправку в Ozon</button>}
      {current.state === 'prepared' && preparedDraft !== draftKey && <p>Параметры изменились. Получите новый предпросмотр.</p>}
      {checkableStates.includes(current.state) && <button type="button" className="ue1c-ghost-button"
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
