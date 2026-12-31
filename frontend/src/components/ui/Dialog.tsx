import { X } from 'lucide-react'
import { useEffect, useId, useRef, type ReactNode } from 'react'
import { cx } from '@/lib/cx'
import { IconButton } from './Button'

/** Built on the native dialog element, which keeps the focus inside. Leaving gives it back to what opened the dialog. */
export function Dialog({
  open,
  onClose,
  title,
  description,
  children,
  footer,
  size = 'sm',
}: {
  open: boolean
  onClose: () => void
  title: string
  description?: ReactNode
  children?: ReactNode
  footer?: ReactNode
  size?: 'sm' | 'md' | 'lg'
}) {
  const ref = useRef<HTMLDialogElement>(null)
  const id = useId()

  useEffect(() => {
    const dialog = ref.current
    if (!dialog || !open) return
    // The browser gives focus back only when a dialog is closed, and this one is taken out of the page instead.
    const opener = document.activeElement
    if (!dialog.open) dialog.showModal()
    return () => {
      if (opener instanceof HTMLElement && opener.isConnected) opener.focus()
    }
  }, [open])

  if (!open) return null
  return (
    // The click handler only closes the dialog from its backdrop. Escape does the same for the keyboard.
    // eslint-disable-next-line jsx-a11y/click-events-have-key-events, jsx-a11y/no-noninteractive-element-interactions
    <dialog
      ref={ref}
      aria-labelledby={id}
      onClose={onClose}
      onCancel={onClose}
      onClick={(event) => event.target === ref.current && onClose()}
      className={cx(
        'max-h-[calc(100dvh-2rem)] w-[calc(100vw-2rem)] animate-pop overflow-hidden rounded-lg bg-surface shadow-float',
        { sm: 'max-w-md', md: 'max-w-xl', lg: 'max-w-4xl' }[size],
      )}
    >
      <div className="flex max-h-[calc(100dvh-2rem)] flex-col">
        <header className="flex items-start justify-between gap-4 px-5 pt-4 pb-3">
          <div className="min-w-0">
            <h2 id={id} className="text-xl font-semibold tracking-[-0.01em]">
              {title}
            </h2>
            {description && <div className="mt-1 text-ink-2">{description}</div>}
          </div>
          <IconButton icon={X} label="Close" onClick={onClose} className="-mt-0.5 -mr-1.5" />
        </header>
        {children && <div className="scroll-slim min-h-0 flex-1 overflow-y-auto px-5 pb-4">{children}</div>}
        {footer && <footer className="flex flex-wrap justify-end gap-2 border-t border-rule px-5 py-3.5">{footer}</footer>}
      </div>
    </dialog>
  )
}
