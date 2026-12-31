import { QueryClient } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router-dom'
import { vi } from 'vitest'
import { Providers } from '@/Providers'
import { routes } from '@/routes'
import * as data from './data'

export interface Call {
  method: string
  path: string
  query: URLSearchParams
  body: unknown
}
type Reply = unknown | ((call: Call) => unknown)

export class Refusal {
  constructor(
    readonly status: number,
    readonly error: { code: string; message: string; details?: unknown },
  ) {}
}

/** Answers requests at the network boundary, so the code under test is everything above fetch. */
export function fakeApi(replies: Record<string, Reply> = {}) {
  const table: Record<string, Reply> = {
    'GET /meta': data.meta,
    'GET /settings': data.settings,
    'GET /system/status': data.status,
    'GET /dashboard': data.dashboard,
    'GET /documents': data.page([data.document()]),
    'GET /review/doc-1': data.workspace(),
    'GET /review/doc-1/next': { waiting: 0, next_id: null },
    ...replies,
  }
  const calls: Call[] = []
  vi.stubGlobal('fetch', async (input: string, init: RequestInit = {}) => {
    const url = new URL(input, 'http://localhost')
    const call: Call = {
      method: init.method ?? 'GET',
      path: url.pathname.replace('/api/v1', ''),
      query: url.searchParams,
      body: init.body ? JSON.parse(String(init.body)) : undefined,
    }
    calls.push(call)
    const key = `${call.method} ${call.path}`
    if (!(key in table)) return new Response(JSON.stringify({ error: { code: 'not_found', message: `No reply for ${key}` } }), { status: 404 })
    const reply = table[key]
    const result = typeof reply === 'function' ? (reply as (call: Call) => unknown)(call) : reply
    if (result instanceof Refusal) return new Response(JSON.stringify({ error: result.error }), { status: result.status })
    if (result instanceof Response) return result
    return new Response(JSON.stringify(result), { status: 200 })
  })
  return {
    calls,
    set: (key: string, reply: Reply) => {
      table[key] = reply
    },
    sent: (key: string) => calls.filter((call) => `${call.method} ${call.path}` === key),
  }
}

export function open(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  const view = render(
    <Providers client={client}>
      <RouterProvider router={router} />
    </Providers>,
  )
  return { ...view, router, user: userEvent.setup() }
}
