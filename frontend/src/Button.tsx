import type { ComponentProps } from 'react'
import './Button.css'

type ButtonProps = ComponentProps<'button'> & {
  variant?: 'secondary' | 'primary'
  size?: 'normal' | 'compact'
}

export function Button({variant = 'secondary', size = 'normal', className = '', type = 'button', ...props}: ButtonProps) {
  return <button type={type} className={('cs-button cs-button-' + variant + ' cs-button-' + size + ' ' + className).trim()} {...props} />
}
