import { screen, waitFor, within } from '@testing-library/react'
import type { ReviewWorkspace } from '@/types/api'
import { document as record, field, workspace } from '@/test/data'
import { fakeApi, open, Refusal } from '@/test/harness'

const total = () => screen.findByRole('textbox', { name: /^Total/ })

test('values are shown in the workspace format, with confidence', async () => {
  fakeApi()
  open('/review/doc-1')
  expect(await total()).toHaveValue('1,571.36')
  expect(screen.getByRole('textbox', { name: /^Invoice date/ })).toHaveValue('04/03/2026')
  expect(screen.getByRole('textbox', { name: /^Due date/ })).toHaveValue('')
  expect(screen.getAllByText('92%').length).toBeGreaterThan(0)
  expect(screen.getAllByText('Not found').length).toBeGreaterThan(0)
})

test('choosing a field shows its evidence and how the score was reached', async () => {
  fakeApi()
  const { user } = open('/review/doc-1')
  await user.click(await total())
  expect(screen.getByText('Total 1571.36')).toBeInTheDocument()
  expect(screen.getByText('Read from page 1', { selector: 'footer' })).toBeInTheDocument()
  await user.click(screen.getByText('How this score was reached'))
  expect(screen.getByText('Found directly beside its label')).toBeInTheDocument()
})

test('choosing a passage on the page moves to its field', async () => {
  fakeApi()
  const { user } = open('/review/doc-1')
  await total()
  await user.click(screen.getByRole('button', { name: 'Evidence for Invoice number' }))
  await waitFor(() => expect(screen.getByRole('textbox', { name: /^Invoice number/ })).toHaveFocus())
})

test('an edit is saved on its own and then marked as corrected', async () => {
  const saved = workspace({
    fields: workspace().fields.map((item) =>
      item.name === 'total_amount' ? { ...item, value: 1600 as never, is_corrected: true, corrected_by: 'Amina' } : item,
    ),
  })
  const server = fakeApi({ 'PATCH /review/doc-1/fields': saved })
  const { user } = open('/review/doc-1')
  const input = await total()
  expect(screen.getByRole('button', { name: /^Save/ })).toBeDisabled()
  await user.clear(input)
  await user.type(input, '1600')
  expect(screen.getByText('1 unsaved change')).toBeInTheDocument()
  server.set('GET /review/doc-1', saved)
  await user.click(screen.getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(server.sent('PATCH /review/doc-1/fields')[0]?.body).toEqual({ changes: [{ name: 'total_amount', value: '1600' }] }))
  await waitFor(() => expect(input).toHaveValue('1,600.00'))
  expect(screen.getAllByText('Corrected').length).toBeGreaterThan(0)
})

test('rows can be edited, added and removed', async () => {
  const server = fakeApi({ 'PATCH /review/doc-1/fields': workspace() })
  const { user } = open('/review/doc-1')
  await total()
  await user.click(screen.getByRole('button', { name: 'Add line' }))
  await user.type(screen.getByLabelText('Description, line 2'), 'Ink')
  await user.type(screen.getByLabelText('Amount, line 2'), '5.50')
  await user.click(screen.getByRole('button', { name: 'Remove line 1' }))
  await user.click(screen.getByRole('button', { name: 'Save' }))
  await waitFor(() =>
    expect(server.sent('PATCH /review/doc-1/fields')[0]?.body).toEqual({
      changes: [{ name: 'line_items', value: [{ description: 'Ink', quantity: null, unit_price: null, amount: '5.50' }] }],
    }),
  )
})

test('a value the server refuses is explained beside its field and stays editable', async () => {
  fakeApi({
    'PATCH /review/doc-1/fields': new Refusal(422, {
      code: 'invalid_fields',
      message: 'Due date is not a valid date.',
      details: { due_date: 'Due date is not a valid date.' },
    }),
  })
  const { user } = open('/review/doc-1')
  const due = await screen.findByRole('textbox', { name: /^Due date/ })
  await user.type(due, 'soon')
  await user.click(screen.getByRole('button', { name: 'Save' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Due date is not a valid date.')
  expect(due).toHaveValue('soon')
  await waitFor(() => expect(due).toHaveFocus())
})

test('missing required fields need a deliberate approval', async () => {
  const issues = [{ code: 'missing_required', severity: 'error', message: 'Invoice number is missing.', field: 'invoice_number' }]
  const approved: ReviewWorkspace = workspace({
    can_edit: false,
    document: record({ status: 'approved' }),
    decision: { status: 'approved', reviewer: 'Amina', comments: 'Checked by phone', updated_at: '2026-05-04T10:00:00Z' },
  })
  const server = fakeApi({
    'GET /review/doc-1': workspace({ issues }),
    'POST /review/doc-1/approve': ({ body }: { body: unknown }) => {
      if (!(body as { acknowledge_issues: boolean }).acknowledge_issues)
        return new Refusal(409, { code: 'unresolved_issues', message: 'Some required information is missing or invalid.' })
      server.set('GET /review/doc-1', approved)
      return approved
    },
  })
  const { user } = open('/review/doc-1')
  expect(await screen.findByRole('region', { name: 'Validation' })).toHaveTextContent('1 problem to fix')
  await user.click(screen.getByRole('button', { name: 'Approve' }))
  const dialog = await screen.findByRole('dialog', { name: 'Approve with problems open?' })
  expect(within(dialog).getByText('Invoice number is missing.')).toBeInTheDocument()
  await user.type(within(dialog).getByLabelText('Note (optional)'), 'Checked by phone')
  await user.click(within(dialog).getByRole('button', { name: 'Approve anyway' }))
  expect(await screen.findByText('Approved by Amina')).toBeInTheDocument()
  expect(server.sent('POST /review/doc-1/approve').at(-1)!.body).toEqual({ acknowledge_issues: true, comments: 'Checked by phone' })
  expect(screen.getByRole('textbox', { name: /^Total/ })).toHaveAttribute('readonly')
  expect(screen.getByRole('button', { name: 'Reopen' })).toBeInTheDocument()
})

test('rejecting requires a reason', async () => {
  const server = fakeApi({ 'POST /review/doc-1/reject': workspace({ can_edit: false, document: record({ status: 'rejected' }) }) })
  const { user } = open('/review/doc-1')
  await total()
  await user.click(screen.getByRole('button', { name: 'Reject' }))
  const dialog = screen.getByRole('dialog')
  await user.click(within(dialog).getByRole('button', { name: 'Reject document' }))
  expect(within(dialog).getByRole('alert')).toHaveTextContent('Write a short reason')
  expect(server.sent('POST /review/doc-1/reject')).toHaveLength(0)
  await user.type(within(dialog).getByLabelText('Reason'), 'Duplicate')
  await user.click(within(dialog).getByRole('button', { name: 'Reject document' }))
  await waitFor(() => expect(server.sent('POST /review/doc-1/reject')[0]?.body).toEqual({ comments: 'Duplicate' }))
})

test('leaving with unsaved changes asks first', async () => {
  fakeApi()
  const { user, router } = open('/review/doc-1')
  await user.type(await total(), '9')
  await user.click(screen.getByRole('link', { name: 'Back to the review list' }))
  const dialog = await screen.findByRole('dialog', { name: 'Leave without saving?' })
  await user.click(within(dialog).getByRole('button', { name: 'Keep editing' }))
  expect(router.state.location.pathname).toBe('/review/doc-1')
  await user.click(screen.getByRole('link', { name: 'Back to the review list' }))
  await user.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Discard changes' }))
  await waitFor(() => expect(router.state.location.pathname).toBe('/review'))
})

test('a failed document shows the reason and offers another attempt', async () => {
  const server = fakeApi({
    'GET /review/doc-1': workspace({
      can_edit: false,
      document: record({ status: 'failed', error_message: 'No readable text was found.' }),
      fields: [],
      attempts: [
        {
          id: 1,
          attempt_number: 1,
          status: 'failed',
          trigger: 'upload',
          stage: 'reading',
          created_at: '2026-05-04T09:00:00Z',
          started_at: '2026-05-04T09:00:00Z',
          completed_at: null,
          duration_ms: 900,
          engine: null,
          error_code: 'no_text',
          error_details: null,
        },
      ],
    }),
    'POST /documents/doc-1/reprocess': record({ status: 'queued' }),
  })
  const { user } = open('/review/doc-1')
  expect(await screen.findByText('No readable text was found.')).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Process again' }))
  const dialog = screen.getByRole('dialog')
  await user.selectOptions(within(dialog).getByLabelText('Language'), 'ar')
  await user.click(within(dialog).getByRole('button', { name: 'Process again' }))
  await waitFor(() => expect(server.sent('POST /documents/doc-1/reprocess')[0]?.body).toEqual({ language: 'ar' }))
})

test('Arabic values are set right to left', async () => {
  fakeApi({ 'GET /review/doc-1': workspace({ fields: [field({ name: 'vendor_name', label: 'Vendor', value: 'شركة الواحة' as never })] }) })
  open('/review/doc-1')
  expect(await screen.findByRole('textbox', { name: 'Vendor' })).toHaveAttribute('dir', 'rtl')
})

test('a deleted document is explained', async () => {
  fakeApi({ 'GET /review/doc-1': new Refusal(404, { code: 'not_found', message: 'This document does not exist.' }) })
  open('/review/doc-1')
  expect(await screen.findByRole('heading', { name: 'This document is no longer here' })).toBeInTheDocument()
})
