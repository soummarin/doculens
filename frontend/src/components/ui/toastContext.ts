import { createContext, use } from 'react'

export interface ToastAction {
  label: string
  run: () => void
}

export interface Toasts {
  success: (text: string, action?: ToastAction) => void
  error: (error: unknown) => void
}

export const ToastContext = createContext<Toasts | null>(null)

export function useToast() {
  const toasts = use(ToastContext)
  if (!toasts) throw new Error('useToast needs a ToastProvider')
  return toasts
}
