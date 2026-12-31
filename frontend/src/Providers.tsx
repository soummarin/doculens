import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'
import { ApiError } from '@/api/client'
import { ToastProvider } from '@/components/ui/Toast'
import { UploadProvider } from '@/features/upload/UploadProvider'

const makeClient = () =>
  new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 5_000,
        // Retry only when nothing answered. Repeating a refused request gives the same refusal.
        retry: (count, error) => error instanceof ApiError && error.offline && count < 2,
        retryDelay: 600,
      },
    },
  })

export function Providers({ children, client: given }: { children: ReactNode; client?: QueryClient }) {
  const [client] = useState(() => given ?? makeClient())
  return (
    <QueryClientProvider client={client}>
      <ToastProvider>
        <UploadProvider>{children}</UploadProvider>
      </ToastProvider>
    </QueryClientProvider>
  )
}
