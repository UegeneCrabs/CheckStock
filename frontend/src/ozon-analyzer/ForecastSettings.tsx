import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { ApiError } from '../ozon/api'
import { Modal } from '../ozon/ui'
import { getForecast, saveForecast } from './api'
import type { AnalyzerStore } from './api'
import './analyzer-dialogs.css'

interface ForecastSettingsProps {
  stores: AnalyzerStore[]
  close: () => void
  onSaved: () => void
}

interface ForecastFormProps extends ForecastSettingsProps {
  store: string
  chooseStore: (store: string) => void
}

interface ForecastDraft {
  values: string[]
  revision: number
}

type Notice = {kind: 'read-error' | 'write-error' | 'success'; text: string}

const title = 'Почасовой прогноз'
const hours = Array.from({length: 24}, (_, hour) => hour)
const maxCoefficient = 1_000_000

function hourLabel(hour: number) {
  return String(hour).padStart(2, '0') + ':00'
}

function forecastDraft(settings: Awaited<ReturnType<typeof getForecast>>): ForecastDraft {
  const values = new Map(settings.hourly_d_coefficients.map(({hour, value}) => [hour, value]))
  return {
    revision: settings.revision,
    values: hours.map(hour => String(values.get(hour) ?? '').replace('.', ',')),
  }
}

function coefficient(input: string) {
  const value = input.trim()
  if (!value) return null
  return /^[+-]?(?:\d+(?:[.,]\d*)?|[.,]\d+)(?:e[+-]?\d+)?$/i.test(value)
    ? Number(value.replace(',', '.'))
    : NaN
}

function forecastError(error: unknown, writing: boolean) {
  if (error instanceof ApiError) {
    if (error.status === 409) {
      return 'Данные изменились. Ваш ввод сохранён в форме. Загрузите сохранённую версию для сравнения.'
    }
    if (error.status < 500) return error.message
  }
  return writing ? 'Не удалось сохранить коэффициенты.' : 'Не удалось загрузить коэффициенты.'
}

function ForecastForm({store, stores, chooseStore, close, onSaved}: ForecastFormProps) {
  const [draft, setDraft] = useState<ForecastDraft | null>(null)
  const [notice, setNotice] = useState<Notice | null>(null)
  const [readNumber, setReadNumber] = useState(0)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    if (!store) return
    const request = new AbortController()

    async function read() {
      try {
        const response = await getForecast(store, request.signal)
        if (!request.signal.aborted) setDraft(forecastDraft(response))
      } catch (error) {
        if (!request.signal.aborted) setNotice({kind: 'read-error', text: forecastError(error, false)})
      } finally {
        if (!request.signal.aborted) setLoading(false)
      }
    }

    queueMicrotask(() => {
      if (!request.signal.aborted) void read()
    })
    return () => request.abort()
  }, [store, readNumber])

  function reload() {
    setNotice(null)
    setLoading(true)
    setReadNumber(number => number + 1)
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!store || !draft || loading || saving || notice?.kind === 'read-error') return
    const hourly_d_coefficients = draft.values.map((input, hour) => ({hour, value: coefficient(input)}))
    if (hourly_d_coefficients.some(({value}) =>
      value !== null && (!Number.isFinite(value) || value < 0 || value > maxCoefficient))) {
      setNotice({kind: 'write-error', text: 'Введите числа от 0 до 1 000 000 или оставьте поле пустым.'})
      return
    }

    setNotice(null)
    setSaving(true)
    try {
      const confirmed = await saveForecast(store, {hourly_d_coefficients, revision: draft.revision})
      setDraft(forecastDraft(confirmed))
      setNotice({kind: 'success', text: 'Сохранено'})
      onSaved()
    } catch (error) {
      setNotice({kind: 'write-error', text: forecastError(error, true)})
    } finally {
      setSaving(false)
    }
  }

  return <form className="ozon-analyzer-forecast-form" onSubmit={(event) => {void save(event)}}>
    <h2>{title}</h2>
    <p>Собственные коэффициенты магазина, время Москвы. Пустое значение означает отсутствие прогноза.</p>
    <label className="ozon-analyzer-forecast-store">Магазин
      <select aria-label="Магазин" value={store} disabled={!stores.length || saving}
        onChange={(event) => chooseStore(event.target.value)}>
        {!stores.length && <option value="">Нет доступных магазинов</option>}
        {stores.map(({slug, name}) => <option key={slug} value={slug}>{name}</option>)}
      </select>
    </label>
    {draft && <div className="ozon-analyzer-forecast-hours">
      {hours.map(hour => <label key={hour}>
        {hourLabel(hour)}
        <input aria-label={'Коэффициент ' + hourLabel(hour)} inputMode="decimal" value={draft.values[hour]}
          disabled={loading || saving} onChange={(event) => {
            const value = event.target.value
            setDraft({
              ...draft,
              values: draft.values.with(hour, value),
            })
          }} />
      </label>)}
    </div>}
    {store && loading && <p role="status">Загрузка…</p>}
    {notice && <p role={notice.kind === 'success' ? 'status' : 'alert'}>{notice.text}</p>}
    <div className="ozon-analyzer-forecast-actions">
      <button type="submit" className="button primary"
        disabled={!draft || loading || saving || notice?.kind === 'read-error'}>
        {saving ? 'Сохраняем…' : 'Сохранить'}
      </button>
      <button type="button" className="button" disabled={!store || loading || saving} onClick={reload}>
        Загрузить сохранённую версию
      </button>
      <button type="button" className="button" onClick={close}>Закрыть</button>
    </div>
  </form>
}

export function ForecastSettings({stores, close, onSaved}: ForecastSettingsProps) {
  const [selectedStore, setSelectedStore] = useState(stores[0]?.slug ?? '')
  const store = stores.some(({slug}) => slug === selectedStore) ? selectedStore : stores[0]?.slug ?? ''

  return <Modal className="ozon-analyzer-forecast" label={title} onClose={close}>
    <ForecastForm stores={stores} key={store} store={store} chooseStore={setSelectedStore} close={close} onSaved={onSaved} />
  </Modal>
}
