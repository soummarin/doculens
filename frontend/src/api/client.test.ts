import { vi } from 'vitest'
import { api, ApiError, fileNameFrom, toApiError, withQuery } from './client'

test('query strings repeat lists and leave out empty values', () => {
  expect(withQuery('/documents', { q: '', status: ['queued', 'processing'], page: 2, type: undefined })).toBe(
    '/api/v1/documents?status=queued&status=processing&page=2',
  )
})

test('server messages are shown as written, anything else is replaced', () => {
  const known = toApiError(409, { error: { code: 'not_approved', message: 'Only approved documents can be exported.' } })
  expect([known.message, known.code, known.status]).toEqual(['Only approved documents can be exported.', 'not_approved', 409])
  expect(toApiError(500, '<html>Traceback</html>').message).toBe('Something went wrong. Try again.')
  expect(toApiError(502, null).offline).toBe(true)
})

test('a server that does not answer gives an offline error', async () => {
  vi.stubGlobal('fetch', () => Promise.reject(new TypeError('Failed to fetch')))
  const error = await api.get('/meta').catch((reason: unknown) => reason)
  expect(error).toBeInstanceOf(ApiError)
  expect((error as ApiError).message).toMatch(/not responding/)
})

test('download names are read from either header form', () => {
  expect(fileNameFrom("attachment; filename*=UTF-8''facture%20%C3%A9t%C3%A9.csv")).toBe('facture été.csv')
  expect(fileNameFrom('attachment; filename="a.xlsx"')).toBe('a.xlsx')
  expect(fileNameFrom(null)).toBeNull()
})
