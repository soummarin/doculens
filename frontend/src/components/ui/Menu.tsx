import type { LucideIcon } from 'lucide-react'
import { useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { cx } from '@/lib/cx'

export interface MenuItem {
  label: string
  icon?: LucideIcon
  onSelect: () => void
  danger?: boolean
  disabled?: boolean
}

type TriggerProps = {
  'aria-haspopup': 'menu'
  'aria-expanded': boolean
  'aria-controls': string | undefined
  onClick: (event: React.MouseEvent<HTMLButtonElement>) => void
}

/** A button menu with the usual keyboard behaviour: arrows, Home, End, Escape and Tab. */
export function Menu({ items, trigger }: { items: MenuItem[]; trigger: (props: TriggerProps) => ReactNode }) {
  const id = useId()
  const list = useRef<HTMLDivElement>(null)
  const [opener, setOpener] = useState<HTMLButtonElement | null>(null)
  const [place, setPlace] = useState<{ right: number; top?: number; bottom?: number } | null>(null)
  const open = place !== null

  useEffect(() => {
    if (!open) return
    list.current?.querySelector<HTMLButtonElement>('button:not(:disabled)')?.focus()
    const dismiss = (event: Event) => {
      if (!list.current?.contains(event.target as Node) && !opener?.contains(event.target as Node)) setPlace(null)
    }
    const away = () => setPlace(null)
    document.addEventListener('pointerdown', dismiss)
    window.addEventListener('scroll', away, true)
    window.addEventListener('resize', away)
    return () => {
      document.removeEventListener('pointerdown', dismiss)
      window.removeEventListener('scroll', away, true)
      window.removeEventListener('resize', away)
    }
  }, [open, opener])

  const close = () => {
    setPlace(null)
    opener?.focus()
  }

  const onKeyDown = (event: KeyboardEvent) => {
    if (event.key === 'Escape') {
      event.stopPropagation()
      return close()
    }
    if (event.key === 'Tab') return setPlace(null)
    const buttons = [...(list.current?.querySelectorAll<HTMLButtonElement>('button:not(:disabled)') ?? [])]
    const at = buttons.indexOf(document.activeElement as HTMLButtonElement)
    const next = { ArrowDown: at + 1, ArrowUp: at - 1, Home: 0, End: buttons.length - 1 }[event.key]
    if (next === undefined) return
    event.preventDefault()
    buttons[(next + buttons.length) % buttons.length]?.focus()
  }

  return (
    <>
      {trigger({
        'aria-haspopup': 'menu',
        'aria-expanded': open,
        'aria-controls': open ? id : undefined,
        onClick: (event) => {
          setOpener(event.currentTarget)
          const box = event.currentTarget.getBoundingClientRect()
          const right = window.innerWidth - box.right
          const below = window.innerHeight - box.bottom > items.length * 36 + 24
          setPlace(open ? null : below ? { right, top: box.bottom + 4 } : { right, bottom: window.innerHeight - box.top + 4 })
        },
      })}
      {open &&
        createPortal(
          <div
            ref={list}
            id={id}
            role="menu"
            tabIndex={-1}
            onKeyDown={onKeyDown}
            style={place}
            className="fixed z-50 min-w-44 animate-pop rounded-md border border-rule bg-surface p-1 shadow-float"
          >
            {items.map((item) => (
              <button
                key={item.label}
                type="button"
                role="menuitem"
                disabled={item.disabled}
                onClick={() => {
                  close()
                  item.onSelect()
                }}
                className={cx(
                  'flex w-full items-center gap-2.5 rounded-sm px-2.5 py-1.5 text-left transition-colors hover:bg-stone focus-visible:bg-stone focus-visible:outline-none disabled:pointer-events-none disabled:opacity-45',
                  item.danger && 'text-crimson',
                )}
              >
                {item.icon && <item.icon aria-hidden className="size-4 shrink-0 opacity-75" strokeWidth={1.75} />}
                {item.label}
              </button>
            ))}
          </div>,
          document.body,
        )}
    </>
  )
}
