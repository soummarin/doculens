import { useMemo } from 'react'
import { useMeta, useSettings } from '@/api/queries'
import { formatDate, formatDateTime, formatDay, formatRelative, type DateFormat } from '@/lib/format'

/** Formatting that follows the workspace settings. */
export function useFormat() {
  const format: DateFormat = useSettings().data?.preferences.date_format ?? 'DD/MM/YYYY'
  return useMemo(
    () => ({
      format,
      day: (iso: string | null | undefined) => formatDay(iso, format),
      date: (timestamp: string | null | undefined) => formatDate(timestamp, format),
      dateTime: (timestamp: string) => formatDateTime(timestamp, format),
      relative: (timestamp: string) => formatRelative(timestamp, format),
    }),
    [format],
  )
}

export function useTypeLabels() {
  const { data } = useMeta()
  return useMemo(() => {
    const labels = new Map(data?.document_types.map((type) => [type.type as string, type.label]))
    return (type: string | null | undefined) => (type ? (labels.get(type) ?? 'Document') : 'Not classified')
  }, [data])
}
