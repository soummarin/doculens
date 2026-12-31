import { createContext, use } from 'react'
import type { ApiError } from '@/api/client'
import type { DocumentSummary } from '@/types/api'

export interface UploadItem {
  id: number
  file: File
  /** ready: chosen, not sent. sending: bytes on their way. accepted: stored by the server. refused: not stored. */
  state: 'ready' | 'sending' | 'accepted' | 'refused'
  /** Share of bytes sent, 0 to 1, as reported by the browser. */
  progress: number
  document?: DocumentSummary
  error?: Pick<ApiError, 'message' | 'code' | 'details'>
}

export interface UploadOptions {
  document_type?: string
  language?: string
  allow_duplicate?: boolean
}

export interface Uploads {
  items: UploadItem[]
  add: (files: Iterable<File>) => void
  remove: (id: number) => void
  /** Forget everything except files still being sent. */
  clear: () => void
  /** Send these files. Used both for the first attempt and to try a refused file again. */
  send: (ids: number[], options?: UploadOptions) => void
}

export const UploadContext = createContext<Uploads | null>(null)

export function useUploads() {
  const uploads = use(UploadContext)
  if (!uploads) throw new Error('useUploads needs an UploadProvider')
  return uploads
}

export const ACCEPT = '.pdf,.png,.jpg,.jpeg,.tif,.tiff'
