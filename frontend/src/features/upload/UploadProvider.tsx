import { useQueryClient } from '@tanstack/react-query'
import { useCallback, useMemo, useRef, useState, type ReactNode } from 'react'
import { ApiError } from '@/api/client'
import { keys } from '@/api/queries'
import { sendFile } from './send'
import { UploadContext, type UploadItem, type UploadOptions, type Uploads } from './uploadContext'

const PARALLEL = 2

/** Lives above the router, so an upload carries on when the user moves to another page. */
export function UploadProvider({ children }: { children: ReactNode }) {
  const client = useQueryClient()
  const [items, setItems] = useState<UploadItem[]>([])
  const counter = useRef(0)
  const waiting = useRef<{ item: UploadItem; options: UploadOptions }[]>([])
  const active = useRef(0)

  const patch = useCallback(
    (id: number, change: Partial<UploadItem>) => setItems((current) => current.map((item) => (item.id === id ? { ...item, ...change } : item))),
    [],
  )

  const enqueue = useCallback(
    (batch: UploadItem[], options: UploadOptions) => {
      const next = (): void => {
        const job = waiting.current.shift()
        if (!job) return
        active.current += 1
        const { item } = job
        void sendFile(item.file, job.options, (progress) => patch(item.id, { progress }))
          .then((response) => patch(item.id, { state: 'accepted', progress: 1, document: response.accepted[0]?.document }))
          .catch((error: ApiError) => patch(item.id, { state: 'refused', error }))
          .finally(() => {
            active.current -= 1
            void client.invalidateQueries({ queryKey: keys.documents })
            void client.invalidateQueries({ queryKey: keys.dashboard })
            next()
          })
      }
      waiting.current.push(...batch.map((item) => ({ item, options })))
      batch.forEach((item) => patch(item.id, { state: 'sending', progress: 0, error: undefined }))
      while (active.current < PARALLEL && waiting.current.length) next()
    },
    [client, patch],
  )

  const value = useMemo<Uploads>(
    () => ({
      items,
      add: (files) => {
        const added = [...files].map((file): UploadItem => ({ id: ++counter.current, file, state: 'ready', progress: 0 }))
        setItems((current) => {
          const same = (a: File, b: File) => a.name === b.name && a.size === b.size && a.lastModified === b.lastModified
          return [...current, ...added.filter((item) => !current.some((other) => other.state === 'ready' && same(other.file, item.file)))]
        })
      },
      remove: (id) => setItems((current) => current.filter((item) => item.id !== id)),
      clear: () => setItems((current) => current.filter((item) => item.state === 'sending')),
      send: (ids, options = {}) =>
        enqueue(
          items.filter((item) => ids.includes(item.id) && ['ready', 'refused'].includes(item.state)),
          options,
        ),
    }),
    [items, enqueue],
  )

  return <UploadContext value={value}>{children}</UploadContext>
}
