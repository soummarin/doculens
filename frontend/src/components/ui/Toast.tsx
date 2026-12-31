import { Check, TriangleAlert, X } from 'lucide-react'
import { useCallback, useMemo, useRef, useState, type ReactNode } from 'react'
import { ApiError } from '@/api/client'
import { cx } from '@/lib/cx'
import { ToastContext, type ToastAction } from './toastContext'

interface Message {
  id: number
  tone: 'success' | 'error'
  text: string
  action?: ToastAction
}

export function ToastProvider({ children }: { children: ReactNode }) {
  const [messages, setMessages] = useState<Message[]>([])
  const counter = useRef(0)

  const dismiss = useCallback((id: number) => setMessages((current) => current.filter((item) => item.id !== id)), [])
  const push = useCallback(
    (tone: Message['tone'], text: string, action?: ToastAction) => {
      const id = ++counter.current
      setMessages((current) => [...current.slice(-2), { id, tone, text, action }])
      setTimeout(() => dismiss(id), tone === 'error' ? 9000 : 5000)
    },
    [dismiss],
  )

  const value = useMemo(
    () => ({
      success: (text: string, action?: ToastAction) => push('success', text, action),
      error: (error: unknown) =>
        push('error', typeof error === 'string' ? error : error instanceof ApiError ? error.message : 'Something went wrong. Try again.'),
    }),
    [push],
  )

  return (
    <ToastContext value={value}>
      {children}
      <div aria-live="polite" role="status" className="pointer-events-none fixed inset-x-4 bottom-4 z-[80] flex flex-col items-center gap-2">
        {messages.map((message) => (
          <div
            key={message.id}
            className="pointer-events-auto flex max-w-lg animate-pop items-center gap-3 rounded-md bg-ink py-2 pr-1.5 pl-3.5 text-paper shadow-float"
          >
            {message.tone === 'success' ? (
              <Check aria-hidden className="size-4 shrink-0 text-[#a9cbb2]" strokeWidth={2.4} />
            ) : (
              <TriangleAlert aria-hidden className="size-4 shrink-0 text-mark" strokeWidth={2} />
            )}
            <span className="py-0.5">{message.text}</span>
            {message.action && (
              <button
                type="button"
                onClick={() => {
                  message.action?.run()
                  dismiss(message.id)
                }}
                className="rounded-sm px-1.5 py-0.5 font-medium text-mark hover:underline"
              >
                {message.action.label}
              </button>
            )}
            <button
              type="button"
              aria-label="Dismiss"
              onClick={() => dismiss(message.id)}
              className={cx('rounded-sm p-1.5 text-paper/65 transition-colors hover:text-paper')}
            >
              <X aria-hidden className="size-3.5" />
            </button>
          </div>
        ))}
      </div>
    </ToastContext>
  )
}
