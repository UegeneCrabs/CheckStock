import { useEffect, useId, useRef, useState } from 'react'
import { ApiError } from '../ozon/api'
import { format } from '../ozon/format'
import { Copy, Modal } from '../ozon/ui'
import { createNote, updateNote } from './api'
import type { AnalyzerData, AnalyzerNote, AnalyzerRow } from './api'
import { days, metrics, shortDate } from './tableModel'
import './analyzer-dialogs.css'

interface AnalyzerDrawerProps {
  row: AnalyzerRow
  data: AnalyzerData
  day: string | null
  close: () => void
  onNoteSaved: (note: AnalyzerNote) => void
}

interface NoteDraft {
  original: AnalyzerNote | undefined
  text: string
}

const title = 'Карточка товара'
const sourceLabels = {
  stock: 'Каталог',
  prices: 'Цена',
  reference: 'Цели и справочник',
  orders: 'Заказы',
  advertising: 'Реклама',
}
const moscowDateTime = new Intl.DateTimeFormat('ru-RU', {
  day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Moscow',
})

function dayLabel(day: string | undefined, full = false) {
  if (!day) return '—'
  return shortDate(day) + (full ? '.' + day.slice(0, 4) : '')
}

function dateTime(value: string | null | undefined) {
  if (!value) return '—'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? '—' : moscowDateTime.format(date) + ' МСК'
}

function noteDraft(note?: AnalyzerNote): NoteDraft {
  return { original: note, text: note?.note ?? '' }
}

function noteError(error: unknown) {
  if (error instanceof ApiError) {
    if (error.status === 409) return 'Данные изменились в другой вкладке. Ваш черновик сохранён в поле.'
    if (error.code === 'current_day_only') return 'Запись можно изменять только за сегодняшний день по Москве.'
    return error.message
  }
  return 'Не удалось сохранить запись. Повторите попытку.'
}

function ProductPhoto({row}: {row: AnalyzerRow}) {
  const [failed, setFailed] = useState('')
  const image = row.image
  return image && failed !== image && /^(https?:\/\/|\/(?!\/))/i.test(image)
    ? <img className="ozon-analyzer-card-photo" src={image} alt={row.name} onError={() => setFailed(image)} />
    : <span className="ozon-analyzer-card-photo" aria-label="Нет фотографии">Ozon</span>
}

function ProductMetrics({row, data}: Pick<AnalyzerDrawerProps, 'row' | 'data'>) {
  const maxOrders = Math.max(1, ...row.week.map(value => value ?? 0))
  const coverage = row.coverage
  const roiQuality = metrics.qualityHelp(metrics.metricQuality(row, 'roi'))
  const drrQuality = metrics.qualityHelp(metrics.metricQuality(row, 'drr'))
  return <details className="ozon-analyzer-card-metrics">
    <summary>Показатели и заказы за неделю</summary>
    <dl className="ozon-analyzer-card-metric-grid">
      <div>
        <dt>Сток{row.stockPartial ? ' · известная часть' : ''}</dt>
        <dd>{format(row.stock)}</dd>
        <small>{row.stockDays == null ? 'Запас дней не рассчитан' : '≈ ' + format(row.stockDays) + ' дней запаса'}</small>
      </div>
      <div>
        <dt>Заказов в сутки · {dayLabel(data.stockPreviousFrom)}–{dayLabel(data.stockPreviousTo)}</dt>
        <dd>{format(row.stockDailyOrders)}</dd>
      </div>
      <div><dt>РОИ · накопительный итог</dt><dd>{format(row.roi, '%')}</dd>{roiQuality && <small>{roiQuality}</small>}</div>
      <div><dt>ДРР · накопительный итог</dt><dd>{format(row.drr, '%')}</dd>{drrQuality && <small>{drrQuality}</small>}</div>
    </dl>
    <p className="ozon-analyzer-dialog-muted">
      Заказы: {coverage?.orders ?? 0}/{coverage?.expected ?? 0} дней ·
      {' '}Реклама: {coverage?.advertising ?? 0}/{coverage?.expected ?? 0} дней.<br />
      {coverage?.roiComplete ? 'Данные ROI полные.' : 'ROI рассчитан по доступным данным.'}
    </p>
    {!coverage?.roiComplete && <details className="ozon-analyzer-dialog-muted">
      <summary>Каких данных не хватает для ROI</summary>
      {coverage?.roiMessages?.length
        ? <ul>{coverage.roiMessages.map(message => <li key={message}>{message}</li>)}</ul>
        : <p>Недостаточно исходных данных.</p>}
    </details>}
    <h3>Заказы по дням</h3>
    <ol className="ozon-analyzer-card-bars" aria-label="Заказы по дням">
      {data.week.map((date, index) => {
        const orders = row.week[index]
        return <li key={date} aria-label={dayLabel(date) + ': ' + format(orders)}
          className={date === data.today ? 'is-today' : ''}>
          <div style={{height: Math.max(3, (orders ?? 0) / maxOrders * 80)}}>
            <b>{format(orders)}</b>
          </div>
          <small>{days[index]}</small>
        </li>
      })}
    </ol>
  </details>
}

export function AnalyzerDrawer({row, data, day, close, onNoteSaved}: AnalyzerDrawerProps) {
  const history = row.noteHistory ?? []
  const editable = (day ?? data.today) === data.today && data.week.includes(data.today)
  const latest = history.findLast(note => note.action_date === data.today && note.can_edit)
  const [draft, setDraft] = useState(() => noteDraft(latest))
  const [saving, setSaving] = useState(false)
  const [notice, setNotice] = useState<{text: string; error: boolean} | null>(null)
  const input = useRef<HTMLTextAreaElement>(null)
  const editorId = useId()
  const firstOnDay = day ? history.find(note => note.action_date === day)?.id : undefined
  const selectedNote = useRef<HTMLElement>(null)
  const barcodes = Array.from(new Set([row.barcode, ...(row.barcodes ?? [])].filter(Boolean)))

  useEffect(() => {
    selectedNote.current?.scrollIntoView({block: 'nearest'})
  }, [day, firstOnDay])

  function selectDraft(note?: AnalyzerNote) {
    setDraft(noteDraft(note))
    setNotice(null)
    input.current?.focus()
  }

  async function save() {
    const text = draft.text.trim()
    if (!editable || saving || !text) return
    setSaving(true)
    setNotice(null)
    try {
      const confirmed = draft.original
        ? await updateNote(draft.original.id, {note: text, previous_note: draft.original.note})
        : await createNote({store: row.store_slug, article: row.article, day: data.today, note: text})
      setDraft(noteDraft(confirmed))
      setNotice({text: 'Запись сохранена', error: false})
      onNoteSaved(confirmed)
    } catch (error) {
      setNotice({text: noteError(error), error: true})
    } finally {
      setSaving(false)
    }
  }

  const weekEnd = data.week.at(-1)
  const notesEnd = weekEnd && weekEnd < data.today ? weekEnd : data.today

  return <Modal className="ozon-analyzer-drawer" label={title} onClose={close} sidePanel>
    <aside className="ozon-analyzer-card" aria-label={title}>
      <div className="ozon-analyzer-card-head">
        <strong>{title}</strong>
        <button type="button" className="ozon-analyzer-card-close" aria-label="Закрыть карточку" onClick={close}>×</button>
      </div>
      <div className="ozon-analyzer-card-body">
        <div className="ozon-analyzer-card-product">
          <ProductPhoto row={row} />
          <div>
            <h2>{row.name}</h2>
            <p>{row.project} · <Copy text={row.article} label="Копировать артикул" className="ozon-analyzer-note-action" /></p>
            <p>{barcodes.join(', ') || '—'}</p>
          </div>
        </div>
        <ProductMetrics row={row} data={data} />
        <h3>Комментарии · {dayLabel(data.week[0])}–{dayLabel(notesEnd)}</h3>
        <div className="ozon-analyzer-note-history">
          {history.length ? history.map(note => <article key={note.id}
            ref={note.id === firstOnDay ? selectedNote : undefined}
            aria-current={day === note.action_date ? 'date' : undefined}>
            <div className="ozon-analyzer-note-head">
              <strong>{dayLabel(note.action_date, true)}</strong>
              {editable && note.action_date === data.today && note.can_edit &&
                <button type="button" className="ozon-analyzer-note-action" disabled={saving}
                  onClick={() => selectDraft(note)}>Изменить</button>}
            </div>
            <p>{note.note}</p>
            <small>{note.user_name} · {dateTime(note.created_at)}</small>
            {note.updated_at && <small>Изменено: {note.updated_by} · {dateTime(note.updated_at)}</small>}
          </article>) : <p className="ozon-analyzer-dialog-muted">С начала выбранной недели записей пока нет.</p>}
        </div>
        {editable && <>
          <div className="ozon-analyzer-note-head">
            <label htmlFor={editorId}>
              {draft.original ? 'Изменить комментарий' : 'Новый комментарий'} · {dayLabel(data.today)}
            </label>
            <button type="button" className="ozon-analyzer-note-action" disabled={saving}
              onClick={() => selectDraft()}>Новая запись</button>
          </div>
          <textarea id={editorId} ref={input} aria-label="Текст заметки" maxLength={4000} disabled={saving}
            value={draft.text} placeholder="Что сделали, что проверить, план действий"
            onChange={(event) => {
              const text = event.target.value
              setDraft(current => ({...current, text}))
              setNotice(null)
            }} />
        </>}
        <details className="ozon-analyzer-dialog-muted">
          <summary>Сохранённые данные</summary>
          {Object.entries(sourceLabels).map(([field, label]) => <p key={field}>{label}: {dateTime(row.updated?.[field])}</p>)}
          <p>ТО факт за {dayLabel(data.turnover_day)}: {format(row.fact, ' ₽')}.
            {' '}Коэф D = {format(row.coeff)} на {data.coefficient_hour}:00 МСК.</p>
        </details>
      </div>
      {editable && <div className="ozon-analyzer-card-foot">
        {notice
          ? <small role={notice.error ? 'alert' : 'status'}>{notice.text}</small>
          : <small>Сегодняшний комментарий</small>}
        <button type="button" className="button primary" disabled={saving || !draft.text.trim()}
          onClick={() => {void save()}}>{saving ? 'Сохраняем…' : 'Сохранить'}</button>
      </div>}
    </aside>
  </Modal>
}
