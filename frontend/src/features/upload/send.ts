import { API, ApiError, toApiError } from '@/api/client'
import type { UploadResponse } from '@/types/api'
import type { UploadOptions } from './uploadContext'

/** XMLHttpRequest, because fetch cannot report how much of a request has been sent. */
export function sendFile(file: File, options: UploadOptions, onProgress: (share: number) => void): Promise<UploadResponse> {
  return new Promise((resolve, reject) => {
    const form = new FormData()
    form.append('files', file)
    if (options.document_type) form.append('document_type', options.document_type)
    if (options.language) form.append('language', options.language)
    if (options.allow_duplicate) form.append('allow_duplicate', 'true')

    const request = new XMLHttpRequest()
    request.open('POST', `${API}/documents`)
    request.responseType = 'json'
    request.upload.onprogress = (event) => event.lengthComputable && onProgress(event.loaded / event.total)
    request.onload = () => {
      const body = request.response as UploadResponse | null
      if (request.status === 201 && body) return resolve(body)
      // A refused file is described in the same shape as an accepted one.
      const refused = body?.rejected?.[0]
      reject(refused ? new ApiError(refused.message, refused.code, request.status, refused.details) : toApiError(request.status, body))
    }
    request.onerror = () => reject(toApiError(0, null))
    request.send(form)
  })
}
