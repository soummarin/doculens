import { RotateCw, TriangleAlert } from 'lucide-react'
import type { ReactNode } from 'react'
import { ApiError } from '@/api/client'
import { cx } from '@/lib/cx'
import { Button } from './Button'

export function Skeleton({ className }: { className?: string }) {
  return <span aria-hidden className={cx('block animate-sheen rounded-sm bg-stone', className)} />
}

export function LoadingRegion({ label, children, className }: { label: string; children: ReactNode; className?: string }) {
  return (
    <div role="status" className={className}>
      <span className="sr-only">{label}</span>
      {children}
    </div>
  )
}

export function EmptyState({
  title,
  children,
  actions,
  className,
}: {
  title: string
  children?: ReactNode
  actions?: ReactNode
  className?: string
}) {
  return (
    <div className={cx('flex flex-col items-start gap-1 py-10', className)}>
      <h2 className="text-lg font-semibold">{title}</h2>
      {children && <div className="max-w-prose text-ink-2">{children}</div>}
      {actions && <div className="mt-4 flex flex-wrap gap-2">{actions}</div>}
    </div>
  )
}

export function ErrorState({
  error,
  onRetry,
  title = 'This page could not be loaded',
  className,
}: {
  error: unknown
  onRetry?: () => void
  title?: string
  className?: string
}) {
  const message = error instanceof ApiError ? error.message : 'Something went wrong. Try again.'
  return (
    <div role="alert" className={cx('flex flex-col items-start gap-1 py-10', className)}>
      <h2 className="flex items-center gap-2 text-lg font-semibold">
        <TriangleAlert aria-hidden className="size-4.5 text-crimson" />
        {title}
      </h2>
      <p className="max-w-prose text-ink-2">{message}</p>
      {onRetry && (
        <Button icon={RotateCw} className="mt-4" onClick={onRetry}>
          Try again
        </Button>
      )}
    </div>
  )
}

const TONES = {
  error: 'border-crimson/30 bg-crimson-soft',
  warning: 'border-ochre/25 bg-ochre-soft',
  info: 'border-rule bg-stone/55',
  success: 'border-sage/25 bg-sage-soft',
}

export function Notice({
  tone = 'info',
  title,
  children,
  actions,
  className,
}: {
  tone?: keyof typeof TONES
  title?: ReactNode
  children?: ReactNode
  actions?: ReactNode
  className?: string
}) {
  return (
    <div className={cx('flex flex-wrap items-center gap-x-4 gap-y-2 rounded-md border px-3.5 py-2.5', TONES[tone], className)}>
      <div className="min-w-0 flex-1 basis-60">
        {title && <p className="font-semibold">{title}</p>}
        {children && <div className={cx(title && 'text-ink-2')}>{children}</div>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  )
}
