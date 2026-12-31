/** The one place that talks to the DocuLens API. Everything stays on this origin. */

export const API = '/api/v1'

export class ApiError extends Error {
  constructor(
    message: string,
    readonly code: string,
    readonly status: number,
    readonly details?: unknown,
  ) {
    super(message)
    this.name = 'ApiError'
  }

  /** Nothing answered, as opposed to the server answering with an error. */
  get offline() {
    return this.status === 0
  }
}

const OFFLINE = 'DocuLens is not responding. Check that the local server is running, then try again.'

export function toApiError(status: number, body: unknown): ApiError {
  const error = (body as { error?: { code?: string; message?: string; details?: unknown } } | null)?.error
  if (error?.message) return new ApiError(error.message, error.code ?? 'error', status, error.details)
  // A development proxy or a stopped server answers with 5xx and no JSON of ours.
  if (status === 0 || status >= 502) return new ApiError(OFFLINE, 'offline', 0)
  return new ApiError('Something went wrong. Try again.', 'unexpected', status)
}

type Query = Record<string, string | number | boolean | null | undefined | string[]>

export function withQuery(path: string, query?: Query) {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(query ?? {})) {
    if (Array.isArray(value)) value.forEach((item) => params.append(key, item))
    else if (value !== undefined && value !== null && value !== '') params.set(key, String(value))
  }
  const text = params.toString()
  return `${API}${path}${text ? `?${text}` : ''}`
}

async function send(method: string, url: string, body?: unknown, signal?: AbortSignal) {
  let response: Response
  try {
    response = await fetch(url, {
      method,
      signal,
      headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch (error) {
    if ((error as Error).name === 'AbortError') throw error
    throw new ApiError(OFFLINE, 'offline', 0)
  }
  if (!response.ok) throw toApiError(response.status, await response.json().catch(() => null))
  return response
}

export async function request<T>(method: string, path: string, options: { query?: Query; body?: unknown; signal?: AbortSignal } = {}): Promise<T> {
  const response = await send(method, withQuery(path, options.query), options.body, options.signal)
  return (await response.json()) as T
}

export const api = {
  get: <T>(path: string, query?: Query, signal?: AbortSignal) => request<T>('GET', path, { query, signal }),
  post: <T>(path: string, body?: unknown) => request<T>('POST', path, { body }),
  put: <T>(path: string, body: unknown) => request<T>('PUT', path, { body }),
  patch: <T>(path: string, body: unknown) => request<T>('PATCH', path, { body }),
  delete: <T>(path: string) => request<T>('DELETE', path),
}

/** Fetch a file and hand it to the browser's own download. Resolves to the saved name. */
export async function download(method: 'GET' | 'POST', path: string, options: { query?: Query; body?: unknown } = {}) {
  const response = await send(method, withQuery(path, options.query), options.body)
  const name = fileNameFrom(response.headers.get('Content-Disposition')) ?? 'doculens-export'
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = name
  document.body.append(anchor)
  anchor.click()
  anchor.remove()
  setTimeout(() => URL.revokeObjectURL(url), 10_000)
  return name
}

export function fileNameFrom(header: string | null) {
  if (!header) return null
  const encoded = /filename\*=(?:UTF-8'')?([^;]+)/i.exec(header)?.[1]
  if (encoded) return decodeURIComponent(encoded.trim())
  return /filename="?([^";]+)"?/i.exec(header)?.[1] ?? null
}

export const pageImage = (documentId: string, page: number, width: number) => withQuery(`/documents/${documentId}/pages/${page}/image`, { width })

export const timeZone = () => Intl.DateTimeFormat().resolvedOptions().timeZone
