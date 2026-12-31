import { LoaderCircle, type LucideIcon } from 'lucide-react'
import type { ButtonHTMLAttributes, ReactNode } from 'react'
import { Link, type LinkProps } from 'react-router-dom'
import { cx } from '@/lib/cx'
import { Tooltip } from './Tooltip'

type Variant = 'primary' | 'secondary' | 'quiet' | 'danger' | 'approve'
type Size = 'sm' | 'md'

const VARIANTS: Record<Variant, string> = {
  primary: 'bg-ember text-white hover:bg-ember-deep active:bg-ember-deep',
  approve: 'bg-sage text-white hover:bg-[#3c5746] active:bg-[#34503f]',
  secondary: 'border border-rule-strong bg-surface text-ink hover:border-ink-3 hover:bg-stone/50 active:bg-stone',
  quiet: 'text-ink-2 hover:bg-stone hover:text-ink active:bg-stone-deep',
  danger: 'bg-crimson text-white hover:bg-[#85212f] active:bg-[#85212f]',
}

const styles = (variant: Variant, size: Size, className?: string) =>
  cx(
    'inline-flex shrink-0 items-center justify-center gap-2 rounded-md font-medium whitespace-nowrap transition-colors duration-100',
    'disabled:pointer-events-none disabled:opacity-45',
    size === 'sm' ? 'h-8 px-2.5 text-sm' : 'h-9 px-3.5 text-base',
    VARIANTS[variant],
    className,
  )

interface Shared {
  variant?: Variant
  size?: Size
  icon?: LucideIcon
  children?: ReactNode
}

export function Button({
  variant = 'secondary',
  size = 'md',
  icon: Icon,
  busy = false,
  className,
  children,
  disabled,
  type = 'button',
  ...rest
}: Shared & { busy?: boolean } & ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button type={type} disabled={disabled || busy} aria-busy={busy || undefined} className={styles(variant, size, className)} {...rest}>
      {busy ? <LoaderCircle aria-hidden className="size-4 animate-spin-slow" /> : Icon && <Icon aria-hidden className="size-4" strokeWidth={1.75} />}
      {children}
    </button>
  )
}

export function ButtonLink({ variant = 'secondary', size = 'md', icon: Icon, className, children, ...rest }: Shared & LinkProps) {
  return (
    <Link className={styles(variant, size, className)} {...rest}>
      {Icon && <Icon aria-hidden className="size-4" strokeWidth={1.75} />}
      {children}
    </Link>
  )
}

/** An icon on its own always carries a name and a tooltip. */
export function IconButton({
  icon: Icon,
  label,
  className,
  pressed,
  side,
  ...rest
}: { icon: LucideIcon; label: string; pressed?: boolean; side?: 'top' | 'bottom' | 'right' } & Omit<
  ButtonHTMLAttributes<HTMLButtonElement>,
  'aria-label'
>) {
  return (
    <Tooltip text={label} side={side}>
      <button
        type="button"
        aria-label={label}
        aria-pressed={pressed}
        className={cx(
          'inline-flex size-8 shrink-0 items-center justify-center rounded-md text-ink-2 transition-colors duration-100',
          'hover:bg-stone hover:text-ink active:bg-stone-deep disabled:pointer-events-none disabled:opacity-35',
          pressed && 'bg-stone text-ink',
          className,
        )}
        {...rest}
      >
        <Icon aria-hidden className="size-4" strokeWidth={1.75} />
      </button>
    </Tooltip>
  )
}
