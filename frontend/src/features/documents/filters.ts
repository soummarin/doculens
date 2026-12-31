import { useCallback, useEffect, useMemo, useRef } from 'react'
import { useSearchParams } from 'react-router-dom'
import type { DocumentQuery } from '@/api/queries'
import { isoDay } from '@/lib/format'

export const PAGE_SIZE = 20

/** Status choices offered in the filter. Some group several stored statuses under one name. */
export const STATUS_CHOICES = [
  { key: 'in_progress', label: 'In progress', values: ['queued', 'processing'] },
  { key: 'processed', label: 'Processed', values: ['needs_review', 'approved', 'rejected'] },
  { key: 'needs_review', label: 'Needs review', values: ['needs_review'] },
  { key: 'approved', label: 'Approved', values: ['approved'] },
  { key: 'rejected', label: 'Rejected', values: ['rejected'] },
  { key: 'failed', label: 'Failed', values: ['failed'] },
]

export const DATE_CHOICES = [
  { key: '', label: 'Any date' },
  { key: 'today', label: 'Today' },
  { key: '7', label: 'Last 7 days' },
  { key: '30', label: 'Last 30 days' },
  { key: 'custom', label: 'Custom dates' },
]

function range(choice: string, params: URLSearchParams) {
  if (choice === 'custom') return { processed_from: params.get('from') ?? undefined, processed_to: params.get('to') ?? undefined }
  if (!choice) return {}
  const start = new Date()
  start.setDate(start.getDate() - (choice === 'today' ? 0 : Number(choice) - 1))
  return { processed_from: isoDay(start), processed_to: isoDay(new Date()) }
}

/** Filters live in the address, so a filtered list can be bookmarked and the back button works. */
export function useDocumentFilters() {
  const [params, setParams] = useSearchParams()

  // The page is redrawn a moment after the address changes. A second choice made in between has to
  // build on the first one, not on what is still on screen.
  const latest = useRef(params)
  useEffect(() => {
    latest.current = params
  }, [params])
  const apply = useCallback(
    (next: URLSearchParams) => {
      latest.current = next
      setParams(next, { replace: true })
    },
    [setParams],
  )

  const update = useCallback(
    (changes: Record<string, string | string[] | null>) => {
      const next = new URLSearchParams(latest.current)
      if (!('page' in changes)) next.delete('page')
      for (const [key, value] of Object.entries(changes)) {
        next.delete(key)
        if (Array.isArray(value)) value.forEach((item) => next.append(key, item))
        else if (value) next.set(key, value)
      }
      apply(next)
    },
    [apply],
  )

  return useMemo(() => {
    const statuses = params.getAll('status')
    const matching = STATUS_CHOICES.find(
      (choice) => choice.values.length === statuses.length && choice.values.every((value) => statuses.includes(value)),
    )
    const when = params.get('when') ?? ''
    const query: DocumentQuery = {
      q: params.get('q') ?? undefined,
      type: params.getAll('type'),
      status: statuses,
      ...range(when, params),
      sort: params.get('sort') ?? 'uploaded',
      order: params.get('order') ?? 'desc',
      page: Number(params.get('page')) || 1,
      page_size: PAGE_SIZE,
    }
    const active = Boolean(query.q || query.type?.length || statuses.length || when)
    return { params, query, update, active, when, statusKey: matching?.key ?? '', clear: () => apply(new URLSearchParams()) }
  }, [params, apply, update])
}
