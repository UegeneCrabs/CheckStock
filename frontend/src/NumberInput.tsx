import { useNumberInput, type NumberInputProps } from './useNumberInput'

export type { NumberInputProps } from './useNumberInput'

export function NumberInput(props: NumberInputProps) {
  const input = useNumberInput(props)
  return <input {...input} />
}
