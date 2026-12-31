import { useId, useRef, useState, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { cx } from '@/lib/cx'

interface Place {
  x: number
  y: number
}

/** Shown on hover and on keyboard focus, dismissed with Escape. */
export function Tooltip({
  text,
  children,
  side = 'bottom',
  className,
  disabled = false,
}: {
  text: ReactNode
  children: ReactNode
  side?: 'top' | 'bottom' | 'right'
  className?: string
  disabled?: boolean
}) {
  const id = useId()
  const anchor = useRef<HTMLSpanElement>(null)
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined)
  const [place, setPlace] = useState<Place | null>(null)

  const show = (delay: number) => {
    if (disabled) return
    clearTimeout(timer.current)
    timer.current = setTimeout(() => {
      const box = anchor.current?.firstElementChild?.getBoundingClientRect() ?? anchor.current?.getBoundingClientRect()
      if (!box) return
      if (side === 'right') setPlace({ x: box.right + 8, y: box.top + box.height / 2 })
      else {
        const x = Math.min(Math.max(box.left + box.width / 2, 72), window.innerWidth - 72)
        setPlace({ x, y: side === 'top' ? box.top - 6 : box.bottom + 6 })
      }
    }, delay)
  }
  const hide = () => {
    clearTimeout(timer.current)
    setPlace(null)
  }

  return (
    // Only listens for events passing through from the control inside it.
    // eslint-disable-next-line jsx-a11y/no-static-element-interactions
    <span
      ref={anchor}
      className={cx('contents', className)}
      onPointerEnter={(event) => event.pointerType === 'mouse' && show(350)}
      onPointerLeave={hide}
      onPointerDown={hide}
      onFocus={(event) => event.target.matches(':focus-visible') && show(0)}
      onBlur={hide}
      onKeyDown={(event) => event.key === 'Escape' && hide()}
      aria-describedby={place && typeof text !== 'string' ? id : undefined}
    >
      {children}
      {place &&
        createPortal(
          <span
            id={id}
            role="tooltip"
            style={{ left: place.x, top: place.y }}
            className={cx(
              'pointer-events-none fixed z-[90] w-max max-w-64 rounded-md bg-ink px-2 py-1 text-xs text-paper',
              side === 'right' ? '-translate-y-1/2' : '-translate-x-1/2',
              side === 'top' && '-translate-y-full',
            )}
          >
            {text}
          </span>,
          document.querySelector('dialog[open]') ?? document.body,
        )}
    </span>
  )
}
