import { NumberInput, type NumberInputProps } from '../NumberInput'
import { Button } from '../Button'
import { Icon } from '../layout/Icon'
import { SelectControl } from '../SelectControl'
import { useId, useState, type ComponentPropsWithoutRef, type ReactNode } from 'react'
import './calculator.css'

export function CalculatorValue({ unit, ...input }: NumberInputProps & {unit: string}) {
  return <span className="ue-calculator-value">
    {input.readOnly ? <input {...input} /> : <NumberInput {...input} />}
    <span aria-hidden="true">{unit}</span>
  </span>
}

export function CalculatorField({ label, unit, input }: {label: ReactNode; unit: string; input: NumberInputProps}) {
  return <label className="ue1c-calculator-row ue-calculator-row">
    <span>{label}</span>
    <CalculatorValue {...input} unit={unit} />
  </label>
}

export function CalculatorGroup({ title, className = '', children }: {
  title: string; className?: string; children: ReactNode
}) {
  const titleId = useId()
  return <section className={'ue-calculator-group ' + className} aria-labelledby={titleId}>
    <h4 id={titleId}>{title}</h4>
    {children}
  </section>
}

interface Details {
  discounts: ReactNode
  taxes: ReactNode
  fees: ReactNode
  costs: ReactNode
  delivery: ReactNode
  category: ReactNode
  deliveryInfo?: ReactNode
  advertising: ReactNode
}

export function CalculatorDetails(details: Details) {
  return <div className="ym-details">
    <div className="ym-tax-rates">
      <CalculatorGroup title="Скидки">{details.discounts}</CalculatorGroup>
      <CalculatorGroup title="Налоги">{details.taxes}</CalculatorGroup>
    </div>
    <CalculatorGroup title="Комиссии и платежи" className="ym-fees">{details.fees}</CalculatorGroup>
    <CalculatorGroup title="Прочие расходы" className="ym-other-costs">{details.costs}</CalculatorGroup>
    <CalculatorGroup title="Логистика" className="ym-delivery">{details.delivery}</CalculatorGroup>
    <div className="ym-category">
      <CalculatorGroup title="Категория">{details.category}</CalculatorGroup>
      {details.deliveryInfo}
    </div>
    {details.advertising}
  </div>
}

export function CalculatorLayout({ summary, prices, expenses, limits, inputsId, detailsId, detailed, details }: {
  summary: SummaryProps; prices: ReactNode; expenses: ReactNode; limits?: ReactNode
  inputsId?: string; detailsId: string; detailed: boolean; details: ReactNode
}) {
  return <>
    <div className="ue-calculator-overview">
      <CalculatorSummary {...summary} />
      <div className="ue-calculator-inputs" id={inputsId}>
        <CalculatorGroup title="Цены">{prices}</CalculatorGroup>
        <CalculatorGroup title="Расходы и выкуп">{expenses}</CalculatorGroup>
        {limits}
      </div>
    </div>
    <div id={detailsId} hidden={!detailed}>
      {details}
    </div>
  </>
}

type SummaryProps = {
  profit: ReactNode
  margin: ReactNode
  roi: ReactNode
  drr?: ReactNode
  targetPrice?: ReactNode
  messages?: string[]
}

function CalculatorSummary({profit, margin, roi, drr, targetPrice, messages}: SummaryProps) {
  return <aside className="ue-calculator-summary">
    <div><span>Чистая прибыль на штуку</span>{profit}</div>
    <div><span>Маржинальность</span>{margin}</div>
    <div><span>ROI</span>{roi}</div>
    {drr !== undefined && <div><span>Общий ДРР</span><strong>{drr}</strong></div>}
    <div><span>Целевая цена</span>{targetPrice ?? <strong>—</strong>}</div>
    {messages?.map(message => <p key={message}>{message}</p>)}
  </aside>
}

function CalculatorMode({ controls, checked, onChange }: {
  controls: string; checked: boolean; onChange: (checked: boolean) => void
}) {
  return <label className="ue1c-calculator-mode">
    <span className="ue-calculator-mode-full">Подробный расчёт</span>
    <span className="ue-calculator-mode-short">Подробно</span>
    <input type="checkbox" role="switch" aria-label="Подробный расчёт" aria-controls={controls}
      checked={checked} onChange={event => onChange(event.target.checked)} />
    <i aria-hidden="true" />
  </label>
}

export function PreviewCategory({options}: {options: string[]}) {
  const [value, setValue] = useState(options[0])
  return <div className="ym-actions">
    <SelectControl searchable label="Выбор категории" value={value} onChange={setValue}
      options={options.map(label => ({value: label, label}))} />
  </div>
}

export function CalculatorTools({ controls, checked, onChange, scheme, schemes, onScheme, help, reset }: {
  controls: string; checked: boolean; onChange: (checked: boolean) => void; scheme?: string
  schemes?: string[]; onScheme?: (value: string) => void
  help: ButtonProps; reset: ButtonProps
}) {
  return <>
    {schemes ? <select className="ue-scheme" aria-label="Модель работы" title="Модель работы"
      value={scheme} onChange={event => onScheme?.(event.target.value)}>
      {schemes.map(item => <option key={item}>{item}</option>)}
    </select> : scheme && <>
      <span className="ym-full">Модель работы · {scheme}</span>
      <span className="ym-short" title="Модель работы">{scheme}</span>
    </>}
    <CalculatorMode controls={controls} checked={checked} onChange={onChange} />
    <button type="button" aria-label={help.title} {...help}><Icon name="help" className="ym-icon" /></button>
    <button type="button" aria-label="Сбросить" title="Сбросить" {...reset}><Icon name="reset" className="ym-icon" /></button>
  </>
}

type ButtonProps = ComponentPropsWithoutRef<'button'>

export function CalculatorFooter({ preview, disabled, calculate, breakEven, save, journal, target, value,
  onSubmit, note, children }: {
  preview: boolean; disabled: boolean
  calculate?: () => void; breakEven?: () => void; save?: ButtonProps; journal?: ButtonProps
  target?: ComponentPropsWithoutRef<'select'>; value?: NumberInputProps
  onSubmit?: () => void; note?: ReactNode; children?: ReactNode
}) {
  return <footer className={preview ? 'ue-demo-actions' : undefined}>
    {note}
    <div className="ym-actions">
      <Button size="compact" variant={preview ? 'secondary' : 'primary'} disabled={disabled} onClick={calculate}>Пересчитать</Button>
      <Button size="compact" variant={preview ? 'secondary' : 'primary'} disabled={disabled} onClick={breakEven}>Цена без убытка</Button>
      <Button size="compact" variant="primary" disabled={disabled} {...save}>Сохранить цену</Button>
      <Button size="compact" variant={preview ? 'secondary' : 'primary'} disabled={disabled} {...journal}>Журнал изменения цен</Button>
    </div>
    <form className="ym-actions" onSubmit={event => {event.preventDefault(); onSubmit?.()}}>
      <label>Подбор цены <select disabled={disabled} {...target}>
        <option value="roi">ROI, %</option>
        <option value="margin">Маржа, ₽</option>
        <option value="margin_percent">Маржинальность, %</option>
      </select></label>
      <NumberInput aria-label="Целевое значение" localized={preview} disabled={disabled} {...value} />
      <Button size="compact" variant="primary" type="submit" disabled={disabled}>Подобрать</Button>
    </form>
    {children}
  </footer>
}
