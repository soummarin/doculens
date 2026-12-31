import type { ReactNode } from 'react'
import { useTitle } from '@/hooks/useTitle'
import { cx } from '@/lib/cx'

export function Page({
  title,
  documentTitle,
  intro,
  actions,
  children,
  width = 'wide',
}: {
  title: string
  documentTitle?: string
  intro?: ReactNode
  actions?: ReactNode
  children: ReactNode
  width?: 'wide' | 'narrow'
}) {
  useTitle(documentTitle ?? title)
  return (
    <div className={cx('mx-auto w-full px-4 pt-7 pb-16 sm:px-8', width === 'wide' ? 'max-w-[84rem]' : 'max-w-4xl')}>
      <header className="flex flex-wrap items-end justify-between gap-x-6 gap-y-4 pb-6">
        <div className="min-w-0">
          <h1 className="text-2xl font-semibold tracking-[-0.018em]">{title}</h1>
          {intro && <div className="mt-1 max-w-prose text-ink-2">{intro}</div>}
        </div>
        {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
      </header>
      {children}
    </div>
  )
}

export function Section({
  title,
  aside,
  children,
  className,
  id,
}: {
  title: string
  aside?: ReactNode
  children: ReactNode
  className?: string
  id?: string
}) {
  return (
    <section aria-label={title} id={id} className={className}>
      <div className="flex min-h-9 items-center justify-between gap-4 border-b border-ink pb-1.5">
        <h2 className="text-lg font-semibold tracking-[-0.005em]">{title}</h2>
        {aside}
      </div>
      {children}
    </section>
  )
}
