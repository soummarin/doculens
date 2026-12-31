import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { analytics, document as record, page, preferences, settings } from '@/test/data'
import { fakeApi, open, Refusal } from '@/test/harness'

const approved = [
  record({ status: 'approved', approved_at: '2026-05-04T10:00:00Z' }),
  record({ id: 'doc-2', party: 'Cafe Marlowe', status: 'approved' }),
]

describe('review queue', () => {
  test('lists what is waiting, oldest first', async () => {
    const server = fakeApi({ 'GET /documents': page([record({ error_count: 1 })]) })
    open('/review')
    expect(await screen.findByText('1 problem to fix')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Start reviewing' })).toHaveAttribute('href', '/review/doc-1')
    const query = server.sent('GET /documents').at(-1)!.query
    expect([query.get('status'), query.get('order')]).toEqual(['needs_review', 'asc'])
  })
  test('says so when nothing is waiting', async () => {
    fakeApi({ 'GET /documents': page([]) })
    open('/review')
    expect(await screen.findByRole('heading', { name: 'Nothing to review' })).toBeInTheDocument()
  })
})

describe('exports', () => {
  test('sends only the selected records, in the chosen format', async () => {
    const server = fakeApi({
      'GET /documents': page(approved),
      'POST /exports': () => new Response('a,b', { headers: { 'Content-Disposition': 'attachment; filename="doculens-line-items.csv"' } }),
    })
    const { user } = open('/exports')
    expect(await screen.findByRole('button', { name: 'Export' })).toBeDisabled()
    await user.click(await screen.findByLabelText('Select Cafe Marlowe'))
    await user.click(screen.getByRole('radio', { name: /^CSV/ }))
    await user.click(screen.getByRole('radio', { name: /^One row per line item/ }))
    await user.click(screen.getByRole('button', { name: 'Export 1 record' }))
    expect(await screen.findByText('Exported doculens-line-items.csv')).toBeInTheDocument()
    expect(server.sent('POST /exports')[0]!.body).toEqual({ document_ids: ['doc-2'], format: 'csv', layout: 'line_items' })
  })
  test('a refused export shows the reason', async () => {
    fakeApi({
      'GET /documents': page(approved),
      'POST /exports': new Refusal(409, { code: 'not_approved', message: 'Only approved documents can be exported.' }),
    })
    const { user } = open('/exports')
    await user.click(await screen.findByLabelText('Select every record on this page'))
    await user.click(screen.getByRole('button', { name: 'Export 2 records' }))
    expect(await screen.findByText('Only approved documents can be exported.')).toBeInTheDocument()
  })
  test('without approved records it points to the review', async () => {
    fakeApi({ 'GET /documents': page([]) })
    open('/exports')
    expect(await screen.findByRole('link', { name: 'Review 3 documents' })).toHaveAttribute('href', '/review')
  })
})

describe('analytics', () => {
  test('shows figures with the counts behind them', async () => {
    fakeApi({ 'GET /analytics': analytics })
    open('/analytics')
    expect(await screen.findByText('75%')).toBeInTheDocument()
    expect(screen.getByText('3 of 4 decisions')).toBeInTheDocument()
    expect(screen.getByText('1 of 6 runs')).toBeInTheDocument()
    expect(screen.getByText('Median processing time')).toBeInTheDocument()
    expect(screen.getByRole('row', { name: /Scans and photos 2 2\.9 s 3\.1 s 3\.3 s/ })).toBeInTheDocument()
    const corrections = screen.getByRole('region', { name: 'Most corrected fields' })
    expect(within(corrections).getByRole('row', { name: 'Total Invoice 1 of 5 20%' })).toBeInTheDocument()
  })
  test('a range is only requested when it makes sense', async () => {
    const server = fakeApi({ 'GET /analytics': analytics })
    open('/analytics')
    await screen.findByText('75%')
    const before = server.sent('GET /analytics').length
    fireEvent.change(screen.getByLabelText('To'), { target: { value: '2020-01-01' } })
    expect(screen.getByRole('alert')).toHaveTextContent('The start date is after the end date.')
    expect(server.sent('GET /analytics')).toHaveLength(before)
    fireEvent.change(screen.getByLabelText('From'), { target: { value: '2019-12-01' } })
    await waitFor(() => expect(server.sent('GET /analytics').at(-1)!.query.get('from_date')).toBe('2019-12-01'))
  })
  test('a quiet period is not drawn as a chart', async () => {
    fakeApi({ 'GET /analytics': { ...analytics, attempts_finished: 0, decisions: 0, documents_uploaded: 0, backlog: 0 } })
    open('/analytics')
    expect(await screen.findByRole('heading', { name: 'Nothing happened in this period' })).toBeInTheDocument()
  })
})

describe('settings', () => {
  test('saves the whole form, and keeps edits while moving between sections', async () => {
    const server = fakeApi({ 'PUT /settings': ({ body }: { body: unknown }) => ({ ...settings, preferences: body }) })
    const { user } = open('/settings/general')
    const name = await screen.findByLabelText('Workspace name')
    expect(screen.queryByRole('button', { name: 'Save changes' })).not.toBeInTheDocument()
    await user.clear(name)
    await user.type(name, 'North office')
    await user.click(screen.getByRole('link', { name: 'Privacy' }))
    await user.selectOptions(await screen.findByLabelText('Remove old documents'), '90')
    await user.click(screen.getByRole('button', { name: 'Save changes' }))
    expect(await screen.findByText('Settings saved')).toBeInTheDocument()
    expect(server.sent('PUT /settings')[0]!.body).toEqual({ ...preferences, workspace_name: 'North office', retention_days: 90 })
  })
  test('a refused value is explained beside its setting', async () => {
    fakeApi({
      'PUT /settings': new Refusal(422, {
        code: 'validation_error',
        message: 'Too high',
        details: [{ field: 'max_upload_mb', message: 'The upload limit cannot be higher than 100 MB.' }],
      }),
    })
    const { user } = open('/settings/processing')
    const limit = await screen.findByLabelText('Largest file, in MB')
    fireEvent.change(limit, { target: { value: '900' } })
    await user.click(screen.getByRole('button', { name: 'Save changes' }))
    await waitFor(() => expect(limit).toHaveAccessibleDescription('The upload limit cannot be higher than 100 MB.'))
  })
  test('clearing needs the workspace name typed exactly', async () => {
    const server = fakeApi({ 'POST /workspace/clear': { deleted: 2 } })
    const { user } = open('/settings/privacy')
    await user.click(await screen.findByRole('button', { name: 'Clear workspace' }))
    const dialog = screen.getByRole('dialog')
    const confirm = within(dialog).getByRole('button', { name: 'Clear workspace' })
    const input = within(dialog).getByLabelText('Type “Marlin Accounts” to confirm')
    await user.type(input, 'marlin')
    expect(confirm).toBeDisabled()
    await user.clear(input)
    await user.type(input, 'Marlin Accounts')
    await user.click(confirm)
    await waitFor(() => expect(server.sent('POST /workspace/clear')[0]?.body).toEqual({ confirmation: 'Marlin Accounts' }))
  })
  test('system status reports each check, including what is missing', async () => {
    fakeApi()
    open('/settings/system')
    expect(await screen.findByText('Tesseract 5.5.6')).toBeInTheDocument()
    expect(screen.getByText('Turned off')).toBeInTheDocument()
    const languages = screen.getByRole('region', { name: 'Recognition languages' })
    expect(within(languages).getByText('Not installed')).toBeInTheDocument()
  })
})
