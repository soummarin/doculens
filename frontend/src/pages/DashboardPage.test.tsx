import { screen, within } from '@testing-library/react'
import { emptyDashboard } from '@/test/data'
import { fakeApi, open, Refusal } from '@/test/harness'

test('shows real totals and links each to its documents', async () => {
  fakeApi()
  open('/')
  const ledger = await screen.findByRole('region', { name: 'Processing status' })
  expect(within(ledger).getByRole('link', { name: '6 Documents' })).toHaveAttribute('href', '/documents')
  expect(within(ledger).getByRole('link', { name: '3 Needs review' })).toHaveAttribute('href', '/documents?status=needs_review')
  expect(within(ledger).getByRole('link', { name: '1 Failed' })).toBeInTheDocument()
  expect(screen.getByText(/3 documents are waiting for your review/)).toBeInTheDocument()
  expect(screen.getByText('100 to 120')).toBeInTheDocument()
})

test('an empty workspace offers samples instead of zeros', async () => {
  const server = fakeApi({ 'GET /dashboard': emptyDashboard, 'POST /documents/samples': { added: 8, already_present: 0, document_ids: [] } })
  const { user } = open('/')
  expect(await screen.findByRole('heading', { name: 'Turn documents into decisions' })).toBeInTheDocument()
  expect(screen.queryByRole('region', { name: 'Processing status' })).not.toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: /sample documents/ }))
  expect(await screen.findByText('Added 8 sample documents')).toBeInTheDocument()
  expect(server.sent('POST /documents/samples')).toHaveLength(1)
})

test('a failed load can be retried', async () => {
  const server = fakeApi({ 'GET /dashboard': new Refusal(500, { code: 'internal_error', message: 'Something went wrong on the server.' }) })
  const { user } = open('/')
  expect(await screen.findByRole('alert')).toHaveTextContent('Something went wrong on the server.')
  server.set('GET /dashboard', emptyDashboard)
  await user.click(screen.getByRole('button', { name: 'Try again' }))
  expect(await screen.findByRole('heading', { name: 'Turn documents into decisions' })).toBeInTheDocument()
})
