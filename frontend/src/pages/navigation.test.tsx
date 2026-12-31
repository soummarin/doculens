import { screen, waitFor, within } from '@testing-library/react'
import { status } from '@/test/data'
import { fakeApi, open } from '@/test/harness'

test('the sidebar moves between pages and marks the current one', async () => {
  fakeApi()
  const { user } = open('/')
  await screen.findByRole('heading', { level: 1, name: 'Overview' })
  const nav = screen.getByRole('navigation', { name: 'Main' })
  await user.click(within(nav).getByRole('link', { name: 'Documents' }))
  expect(await screen.findByRole('heading', { level: 1, name: 'Documents' })).toBeInTheDocument()
  expect(within(nav).getByRole('link', { name: 'Documents' })).toHaveAttribute('aria-current', 'page')
  expect(document.title).toBe('Documents | DocuLens')
  await user.click(within(nav).getByRole('link', { name: 'Settings' }))
  expect(await screen.findByLabelText('Workspace name')).toHaveValue('Marlin Accounts')
})

test('the review link carries the real number waiting', async () => {
  fakeApi()
  open('/settings/general')
  expect(await screen.findByRole('link', { name: /^Review\s*3 waiting$/ })).toBeInTheDocument()
})

test('a collapsed sidebar keeps its links named and is remembered', async () => {
  fakeApi()
  const { user, unmount } = open('/documents')
  await user.click(screen.getByRole('button', { name: 'Collapse sidebar' }))
  expect(screen.getByRole('link', { name: 'Analytics' })).toBeInTheDocument()
  unmount()
  open('/documents')
  expect(screen.getByRole('button', { name: 'Expand sidebar' })).toBeInTheDocument()
})

test('an unknown address explains itself', async () => {
  fakeApi()
  open('/nowhere')
  expect(await screen.findByRole('heading', { name: 'There is no page at this address' })).toBeInTheDocument()
})

test('a stopped worker is announced on every page', async () => {
  fakeApi({
    'GET /system/status': { ...status, worker: { status: 'unavailable', summary: 'Not running', detail: 'Start it with ./doculens worker' } },
  })
  open('/documents')
  expect(await screen.findByText('Documents are not being processed')).toBeInTheDocument()
  expect(screen.getByText('Start it with ./doculens worker')).toBeInTheDocument()
})

test('"/" focuses search, and Enter opens the full results', async () => {
  const server = fakeApi()
  const { user, router } = open('/settings/general')
  await screen.findByLabelText('Workspace name')
  await user.keyboard('/')
  const search = screen.getByRole('combobox', { name: 'Search documents' })
  expect(search).toHaveFocus()
  await user.type(search, 'halden')
  expect(await screen.findByRole('option', { name: /Halden Stationers/ })).toBeInTheDocument()
  await user.keyboard('{Enter}')
  await waitFor(() => expect(router.state.location.search).toBe('?q=halden'))
  expect(server.sent('GET /documents').at(-1)!.query.get('q')).toBe('halden')
})
