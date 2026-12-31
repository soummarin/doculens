import type { KeyboardEvent, ReactNode } from 'react'
import { cx } from '@/lib/cx'

export interface Tab<T extends string> {
  id: T
  label: string
  badge?: ReactNode
}

export function Tabs<T extends string>({
  tabs,
  value,
  onChange,
  label,
  className,
}: {
  tabs: Tab<T>[]
  value: T
  onChange: (id: T) => void
  label: string
  className?: string
}) {
  const onKeyDown = (event: KeyboardEvent<HTMLButtonElement>) => {
    const at = tabs.findIndex((tab) => tab.id === value)
    const next = { ArrowRight: at + 1, ArrowLeft: at - 1, Home: 0, End: tabs.length - 1 }[event.key]
    if (next === undefined) return
    event.preventDefault()
    const tab = tabs[(next + tabs.length) % tabs.length]
    if (!tab) return
    onChange(tab.id)
    document.getElementById(`tab-${tab.id}`)?.focus()
  }
  return (
    <div role="tablist" aria-label={label} className={cx('flex gap-5 border-b border-rule', className)}>
      {tabs.map((tab) => (
        <button
          key={tab.id}
          id={`tab-${tab.id}`}
          type="button"
          role="tab"
          aria-selected={tab.id === value}
          aria-controls={`panel-${tab.id}`}
          tabIndex={tab.id === value ? 0 : -1}
          onClick={() => onChange(tab.id)}
          onKeyDown={onKeyDown}
          className={cx(
            '-mb-px flex items-center gap-1.5 border-b-2 py-2.5 font-medium transition-colors',
            tab.id === value ? 'border-ink text-ink' : 'border-transparent text-ink-2 hover:text-ink',
          )}
        >
          {tab.label}
          {tab.badge}
        </button>
      ))}
    </div>
  )
}

export function TabPanel({ id, children, className }: { id: string; children: ReactNode; className?: string }) {
  return (
    <div role="tabpanel" id={`panel-${id}`} aria-labelledby={`tab-${id}`} tabIndex={0} className={cx('focus-visible:outline-none', className)}>
      {children}
    </div>
  )
}
