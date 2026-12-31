import { keepPreviousData, useMutation, useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query'
import type {
  AnalyticsResponse,
  Attempt,
  AuditEntry,
  DashboardResponse,
  DocumentPage,
  DocumentStatus,
  DocumentSummary,
  ExportRequest,
  FieldChange,
  Meta,
  PageText,
  Preferences,
  QueueNeighbours,
  ReprocessRequest,
  ReviewWorkspace,
  SamplesResponse,
  SettingsResponse,
  SystemStatus,
} from '@/types/api'
import { api, download, timeZone } from './client'

export const keys = {
  meta: ['meta'] as const,
  dashboard: ['dashboard'] as const,
  documents: ['documents'] as const,
  review: (id: string) => ['review', id] as const,
  analytics: ['analytics'] as const,
  settings: ['settings'] as const,
  status: ['status'] as const,
}

const IN_PROGRESS: DocumentStatus[] = ['uploaded', 'queued', 'processing']
export const isInProgress = (status: DocumentStatus) => IN_PROGRESS.includes(status)
export const isReviewable = (status: DocumentStatus) => ['needs_review', 'approved', 'rejected'].includes(status)

/** Poll while the worker has something to do. Otherwise rely on focus and invalidation. */
const POLL = 1200

export const useMeta = () =>
  useQuery({ queryKey: keys.meta, queryFn: ({ signal }) => api.get<Meta>('/meta', undefined, signal), staleTime: Infinity })

export const useDashboard = () =>
  useQuery({
    queryKey: keys.dashboard,
    queryFn: ({ signal }) => api.get<DashboardResponse>('/dashboard', { tz: timeZone() }, signal),
    refetchInterval: (query) => (query.state.data?.totals.in_progress ? POLL : false),
  })

export interface DocumentQuery {
  q?: string
  type?: string[]
  status?: string[]
  processed_from?: string
  processed_to?: string
  id?: string[]
  sort?: string
  order?: string
  page?: number
  page_size?: number
}

export const useDocuments = (query: DocumentQuery, options: { enabled?: boolean } = {}) =>
  useQuery({
    queryKey: [...keys.documents, query],
    queryFn: ({ signal }) => api.get<DocumentPage>('/documents', { ...query, tz: timeZone() }, signal),
    placeholderData: keepPreviousData,
    enabled: options.enabled,
    refetchInterval: (state) => (state.state.data?.items.some((item) => isInProgress(item.status)) ? POLL : false),
  })

export const useReview = (id: string) =>
  useQuery({
    queryKey: keys.review(id),
    queryFn: ({ signal }) => api.get<ReviewWorkspace>(`/review/${id}`, undefined, signal),
    refetchInterval: (query) => (query.state.data && isInProgress(query.state.data.document.status) ? POLL : false),
  })

export const useNextInQueue = (id: string) =>
  useQuery({
    queryKey: [...keys.review(id), 'next'],
    queryFn: ({ signal }) => api.get<QueueNeighbours>(`/review/${id}/next`, undefined, signal),
  })

export const usePageText = (id: string, enabled: boolean) =>
  useQuery({
    queryKey: [...keys.review(id), 'text'],
    queryFn: ({ signal }) => api.get<PageText[]>(`/documents/${id}/text`, undefined, signal),
    enabled,
  })

export const useHistory = (id: string, enabled: boolean) =>
  useQuery({
    queryKey: [...keys.review(id), 'history'],
    queryFn: ({ signal }) => api.get<AuditEntry[]>(`/documents/${id}/history`, undefined, signal),
    enabled,
  })

export const useAttempts = (id: string, enabled: boolean) =>
  useQuery({
    queryKey: [...keys.review(id), 'attempts'],
    queryFn: ({ signal }) => api.get<Attempt[]>(`/documents/${id}/attempts`, undefined, signal),
    enabled,
  })

export const useAnalytics = (from: string, to: string) =>
  useQuery({
    queryKey: [...keys.analytics, from, to],
    queryFn: ({ signal }) => api.get<AnalyticsResponse>('/analytics', { from_date: from, to_date: to, tz: timeZone() }, signal),
    placeholderData: keepPreviousData,
    enabled: Boolean(from && to),
  })

export const useSettings = () =>
  useQuery({
    queryKey: keys.settings,
    queryFn: ({ signal }) => api.get<SettingsResponse>('/settings', undefined, signal),
    staleTime: 60_000,
  })

export const useSystemStatus = (enabled = true) =>
  useQuery({
    queryKey: keys.status,
    queryFn: ({ signal }) => api.get<SystemStatus>('/system/status', undefined, signal),
    enabled,
    refetchInterval: 15_000,
  })

/** Lists, totals and charts all depend on the same rows, so they are refreshed together. */
export function refreshAll(client: QueryClient) {
  return Promise.all(
    [keys.dashboard, keys.documents, keys.analytics, ['review'], keys.status].map((queryKey) => client.invalidateQueries({ queryKey })),
  )
}

function useAction<Input, Output>(run: (input: Input) => Promise<Output>, after?: (client: QueryClient, output: Output) => void) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: run,
    onSuccess: (output) => {
      after?.(client, output)
      void refreshAll(client)
    },
  })
}

export const useAddSamples = () => useAction(() => api.post<SamplesResponse>('/documents/samples'))

export const useDeleteDocuments = () => useAction((ids: string[]) => api.post<{ deleted: number }>('/documents/delete', { document_ids: ids }))

export const useReprocess = () =>
  useAction(({ id, ...body }: ReprocessRequest & { id: string }) => api.post<DocumentSummary>(`/documents/${id}/reprocess`, body))

const storeWorkspace = (client: QueryClient, workspace: ReviewWorkspace) => client.setQueryData(keys.review(workspace.document.id), workspace)

export const useSaveFields = (id: string) =>
  useAction((changes: FieldChange[]) => api.patch<ReviewWorkspace>(`/review/${id}/fields`, { changes }), storeWorkspace)

export const useApprove = (id: string) =>
  useAction((input: { comments?: string; acknowledge_issues: boolean }) => api.post<ReviewWorkspace>(`/review/${id}/approve`, input), storeWorkspace)

export const useReject = (id: string) =>
  useAction((comments: string) => api.post<ReviewWorkspace>(`/review/${id}/reject`, { comments }), storeWorkspace)

export const useReopen = (id: string) => useAction(() => api.post<ReviewWorkspace>(`/review/${id}/reopen`), storeWorkspace)

export const useSaveSettings = () =>
  useAction(
    (preferences: Preferences) => api.put<SettingsResponse>('/settings', preferences),
    (client, saved) => client.setQueryData(keys.settings, saved),
  )

export const useClearWorkspace = () => useAction((confirmation: string) => api.post<{ deleted: number }>('/workspace/clear', { confirmation }))

export const useExport = () => useMutation({ mutationFn: (body: ExportRequest) => download('POST', '/exports', { body }) })
