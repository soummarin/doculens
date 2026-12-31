import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
import { document as record, page } from '@/test/data'
import { fakeApi, open, Refusal } from '@/test/harness'

const two = [record(), record({ id: 'doc-2', filename: 'receipt-2.png', party: 'Cafe Marlowe', status: 'approved', document_type: 'receipt' })]

test('filters are sent to the server and kept in the address', async () => {
  const server = fakeApi({ 'GET /documents': page(two) })
  const { user, router } = open('/documents')
  await screen.findByRole('link', { name: 'Halden Stationers' })
  await user.selectOptions(screen.getByLabelText('Type'), 'receipt')
  await user.selectOptions(screen.getByLabelText('Status'), 'In progress')
  await user.type(screen.getByLabelText('Search this list'), 'cafe')
  await waitFor(() => expect(server.sent('GET /documents').at(-1)!.query.get('q')).toBe('cafe'))
  const last = server.sent('GET /documents').at(-1)!.query
  expect(last.get('type')).toBe('receipt')
  expect(last.getAll('status')).toEqual(['queued', 'processing'])
  expect(router.state.location.search).toContain('type=receipt')
  await user.click(screen.getByRole('button', { name: 'Clear' }))
  await waitFor(() => expect(router.state.location.search).toBe(''))
  expect(screen.getByLabelText('Search this list')).toHaveValue('')
})

test('column headings sort, and a second press reverses the order', async () => {
  const server = fakeApi({ 'GET /documents': page(two) })
  const { user } = open('/documents')
  await user.click(await screen.findByRole('button', { name: 'Document' }))
  await waitFor(() => expect(server.sent('GET /documents').at(-1)!.query.get('sort')).toBe('name'))
  expect(screen.getByRole('columnheader', { name: 'Document' })).toHaveAttribute('aria-sort', 'ascending')
  await user.click(screen.getByRole('button', { name: 'Document' }))
  await waitFor(() => expect(server.sent('GET /documents').at(-1)!.query.get('order')).toBe('desc'))
})

test('bulk delete asks first, then deletes exactly what was selected', async () => {
  const server = fakeApi({ 'GET /documents': page(two), 'POST /documents/delete': { deleted: 2 } })
  const { user } = open('/documents')
  await user.click(await screen.findByLabelText('Select every document on this page'))
  const bar = screen.getByRole('region', { name: 'Selected documents' })
  expect(bar).toHaveTextContent('2 documents selected')
  expect(within(bar).getByRole('button', { name: 'Export' })).toBeDisabled()
  await user.click(within(bar).getByRole('button', { name: 'Delete' }))
  expect(server.sent('POST /documents/delete')).toHaveLength(0)
  await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Delete 2 documents' }))
  await waitFor(() => expect(server.sent('POST /documents/delete')[0]?.body).toEqual({ document_ids: ['doc-1', 'doc-2'] }))
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  expect(screen.queryByRole('region', { name: 'Selected documents' })).not.toBeInTheDocument()
})

test('cancelling a delete changes nothing', async () => {
  const server = fakeApi({ 'GET /documents': page(two) })
  const { user } = open('/documents')
  await user.click(await screen.findByRole('button', { name: 'Actions for invoice-1.pdf' }))
  await user.click(screen.getByRole('menuitem', { name: 'Delete' }))
  await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Cancel' }))
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  expect(server.sent('POST /documents/delete')).toHaveLength(0)
})

test('the row menu works from the keyboard', async () => {
  fakeApi({ 'GET /documents': page(two) })
  const { user } = open('/documents')
  const button = await screen.findByRole('button', { name: 'Actions for receipt-2.png' })
  button.focus()
  await user.keyboard('{Enter}')
  expect(screen.getByRole('menuitem', { name: 'Open' })).toHaveFocus()
  await user.keyboard('{End}')
  expect(screen.getByRole('menuitem', { name: 'Delete' })).toHaveFocus()
  await user.keyboard('{Escape}')
  expect(screen.queryByRole('menu')).not.toBeInTheDocument()
  expect(button).toHaveFocus()
})

test('statuses, failures and progress are written out', async () => {
  fakeApi({
    'GET /documents': page([
      record({ id: 'a', status: 'processing', job: { attempt_number: 1, status: 'processing', stage: 'reading', pages_done: 1, pages_total: 4 } }),
      record({ id: 'b', status: 'failed', error_message: 'No readable text was found.' }),
      record({ id: 'c', error_count: 1, warning_count: 1 }),
    ]),
  })
  open('/documents')
  expect(await screen.findByText('Reading page 2 of 4')).toBeInTheDocument()
  expect(screen.getByText('No readable text was found.')).toBeInTheDocument()
  expect(screen.getByText('2 things to check')).toBeInTheDocument()
})

test('no matches, no documents and a failed load are told apart', async () => {
  const server = fakeApi({ 'GET /documents': page([]) })
  const { unmount } = open('/documents?status=failed')
  expect(await screen.findByRole('heading', { name: 'No documents match these filters' })).toBeInTheDocument()
  unmount()
  const second = open('/documents')
  expect(await screen.findByRole('heading', { name: 'No documents yet' })).toBeInTheDocument()
  second.unmount()
  server.set('GET /documents', new Refusal(500, { code: 'internal_error', message: 'The database is locked.' }))
  open('/documents')
  expect(await screen.findByRole('alert')).toHaveTextContent('The database is locked.')
})

test('pages are requested from the server', async () => {
  const server = fakeApi({
    'GET /documents': ({ query }: { query: URLSearchParams }) => page(two, { total: 45, pages: 3, page: Number(query.get('page')) }),
  })
  const { user } = open('/documents')
  expect(await screen.findByText('1 to 20 of 45 documents')).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Next page' }))
  expect(await screen.findByText('21 to 40 of 45 documents')).toBeInTheDocument()
  expect(server.sent('GET /documents').at(-1)!.query.get('page')).toBe('2')
})

test('two choices made in quick succession build on each other', async () => {
  fakeApi({ 'GET /documents': page([]) })
  const { router } = open('/documents?q=norrvik&type=invoice')
  const clear = await screen.findByRole('button', { name: 'Clear filters' })
  const status = screen.getByLabelText('Status')
  // One act, so nothing is redrawn between the two.
  act(() => {
    fireEvent.click(clear)
    fireEvent.change(status, { target: { value: 'needs_review' } })
  })
  await waitFor(() => expect(router.state.location.search).toBe('?status=needs_review'))
})
