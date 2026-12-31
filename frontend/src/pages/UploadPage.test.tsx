import { act, fireEvent, screen, waitFor } from '@testing-library/react'
import { vi } from 'vitest'
import { document as record, page } from '@/test/data'
import { fakeApi, open } from '@/test/harness'

/** Stands in for the browser's request object, driven by hand so progress can be observed. */
class FakeRequest {
  static all: FakeRequest[] = []
  upload: { onprogress?: (event: unknown) => void } = {}
  onload?: () => void
  onerror?: () => void
  status = 0
  response: unknown = null
  responseType = ''
  form = new FormData()
  open() {}
  send(form: FormData) {
    this.form = form
    FakeRequest.all.push(this)
  }
  progress(share: number) {
    act(() => this.upload.onprogress?.({ lengthComputable: true, loaded: share * 100, total: 100 }))
  }
  reply(status: number, response: unknown) {
    this.status = status
    this.response = response
    act(() => this.onload?.())
  }
}

const file = (name: string, size = 1200, type = 'application/pdf') => {
  const made = new File(['x'], name, { type, lastModified: 1 })
  Object.defineProperty(made, 'size', { value: size })
  return made
}

beforeEach(() => {
  FakeRequest.all = []
  vi.stubGlobal('XMLHttpRequest', FakeRequest)
})

test('chosen files are listed with format and size, and can be removed before sending', async () => {
  fakeApi()
  const { user } = open('/upload')
  await user.upload(screen.getByLabelText('Choose files'), [file('a.pdf'), file('b.png', 2_400_000, 'image/png')])
  expect(screen.getByText('PDF, 1.2 KB')).toBeInTheDocument()
  expect(screen.getByText('PNG, 2.4 MB')).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Remove a.pdf' }))
  expect(screen.queryByText('a.pdf')).not.toBeInTheDocument()
  expect(FakeRequest.all).toHaveLength(0)
  expect(screen.getByRole('button', { name: 'Upload 1 file' })).toBeEnabled()
})

test('real progress is shown, then the way to the review', async () => {
  fakeApi({ 'GET /documents': page([record()]) })
  const { user } = open('/upload')
  await user.upload(screen.getByLabelText('Choose files'), file('invoice-1.pdf'))
  await screen.findByRole('option', { name: 'Receipt' })
  await user.selectOptions(screen.getByLabelText('Document type'), 'invoice')
  await user.click(screen.getByRole('button', { name: 'Upload 1 file' }))
  const request = FakeRequest.all[0]!
  expect((request.form.get('files') as File).name).toBe('invoice-1.pdf')
  expect(request.form.get('document_type')).toBe('invoice')
  request.progress(0.4)
  expect(screen.getByText('Sending, 40%')).toBeInTheDocument()
  request.reply(201, { accepted: [{ filename: 'invoice-1.pdf', document: record({ status: 'queued' }) }], rejected: [] })
  expect(await screen.findByText('Read as invoice')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Review document' })).toHaveAttribute('href', '/review/doc-1')
})

test('a refused file explains why, and a duplicate can be sent again on purpose', async () => {
  fakeApi()
  const { user } = open('/upload')
  await user.upload(screen.getByLabelText('Choose files'), file('copy.pdf'))
  await user.click(screen.getByRole('button', { name: 'Upload 1 file' }))
  FakeRequest.all[0]!.reply(422, {
    accepted: [],
    rejected: [
      {
        filename: 'copy.pdf',
        code: 'duplicate',
        message: 'This file is already in the workspace.',
        details: { document_id: 'doc-1', filename: 'invoice-1.pdf' },
      },
    ],
  })
  expect(await screen.findByRole('alert')).toHaveTextContent('This file is already in the workspace.')
  expect(screen.getByRole('link', { name: 'Open the existing one' })).toHaveAttribute('href', '/review/doc-1')
  await user.click(screen.getByRole('button', { name: 'Upload anyway' }))
  expect(FakeRequest.all[1]!.form.get('allow_duplicate')).toBe('true')
})

test('a file over the limit is stopped before it is sent', async () => {
  fakeApi()
  const { user } = open('/upload')
  await screen.findByText(/up to 25 MB each/)
  await user.upload(screen.getByLabelText('Choose files'), file('huge.pdf', 30 * 1024 * 1024))
  expect(screen.getByRole('alert')).toHaveTextContent('larger than the 25 MB limit')
  expect(screen.getByRole('button', { name: 'Upload 0 files' })).toBeDisabled()
})

test('files dropped on any page wait on the upload page for confirmation', async () => {
  fakeApi()
  const { router } = open('/documents')
  await screen.findByRole('link', { name: 'Halden Stationers' })
  const dataTransfer = { types: ['Files'], files: [file('dropped.pdf')] }
  fireEvent.dragEnter(window, { dataTransfer })
  expect(screen.getByText('Drop to add these files')).toBeInTheDocument()
  fireEvent.drop(window, { dataTransfer })
  await waitFor(() => expect(router.state.location.pathname).toBe('/upload'))
  expect(screen.getByText('dropped.pdf')).toBeInTheDocument()
  expect(FakeRequest.all).toHaveLength(0)
})
