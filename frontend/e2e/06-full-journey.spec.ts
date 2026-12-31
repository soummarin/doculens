import { execFileSync } from 'node:child_process'
import path from 'node:path'
import { expect, openDocument, sample, test, upload } from './helpers'

test.describe.configure({ mode: 'serial' })
test.use({ workspace: 'full-journey' })

const python = path.join(import.meta.dirname, '..', '..', 'backend', '.venv', 'bin', 'python')

// The same rule serve.mjs puts on the application. It has to be shown to work, or the last test proves nothing.
const LOCAL_ONLY = '(version 1)(allow default)(deny network-outbound (remote ip))(allow network-outbound (remote ip "localhost:*"))'
const TRY_OUTSIDE = `
import socket
try:
    socket.create_connection(("192.0.2.1", 443), 2)
    print("connected")
except PermissionError:
    print("refused by the system")
except OSError as error:
    print(error)
`

/** Opens the workbook with a spreadsheet library, as another program would, and returns every sheet as rows. */
const READ_WORKBOOK = `
import json, sys, openpyxl
book = openpyxl.load_workbook(open(sys.argv[1], "rb"))
print(json.dumps({s.title: [list(r) for r in s.iter_rows(values_only=True)] for s in book}, default=str))
`

test('several documents are read together: a digital invoice, a scan and an Arabic page', async ({ page }) => {
  test.setTimeout(120_000) // OCR takes its time when the computer is busy.
  await upload(page, ['invoice-halden-pryce.pdf', 'claim-form-scan.pdf', 'invoice-al-waha.tiff', 'purchase-order-88213.pdf'].map(sample))
  await expect(page.getByText('Read as invoice')).toHaveCount(2, { timeout: 90_000 })
  await expect(page.getByText('Read as insurance claim')).toBeVisible()
  await expect(page.getByText('Read as purchase order')).toBeVisible()
})

test('records are found by type and by an amount as people write it', async ({ page }) => {
  await page.goto('/documents')
  await page.getByRole('combobox', { name: 'Type' }).selectOption('insurance_claim')
  await expect(page.getByText('1 to 1 of 1 document')).toBeVisible()
  await expect(page.getByRole('link', { name: 'Marguerite Ostrander' })).toBeVisible()
  await page.goto(`/documents?q=${encodeURIComponent('$1,571.36')}`)
  await expect(page.getByRole('link', { name: 'Halden & Pryce Stationers LLC' })).toBeVisible()
  await expect(page.getByText('1 to 1 of 1 document')).toBeVisible()
})

test('Arabic fields are shown right to left with their evidence on the page', async ({ page }) => {
  await openDocument(page, 'invoice-al-waha.tiff')
  const vendor = page.getByRole('textbox', { name: 'Vendor', exact: true })
  await expect(vendor).toHaveValue('شركة الواحة للتجهيزات المكتبية')
  expect(await vendor.evaluate((input) => getComputedStyle(input).direction)).toBe('rtl')
  await vendor.click()
  await expect(page.getByRole('blockquote')).toContainText('شركة الواحة')
  const mark = await page.getByRole('button', { name: 'Evidence for Vendor', includeHidden: true, exact: true }).first().boundingBox()
  const sheet = await page.getByRole('img', { name: /^Page 1/ }).boundingBox()
  expect(mark!.x).toBeGreaterThan(sheet!.x + sheet!.width / 2) // Arabic lines begin on the right.
})

test('correct and approve one, reject another with a reason, and reopen it', async ({ page }) => {
  await openDocument(page, 'invoice-halden-pryce.pdf')
  await page.getByRole('textbox', { name: 'Payment terms' }).fill('30 days net')
  await page.getByRole('button', { name: 'Save', exact: true }).click()
  await expect(page.getByText('Saved 1 change')).toBeVisible()
  await page.getByRole('button', { name: 'Approve' }).click()
  await expect(page.getByText('Approved by Local user')).toBeVisible()

  await openDocument(page, 'claim-form-scan.pdf')
  await page.getByRole('button', { name: 'Reject' }).click()
  await page.getByLabel('Reason').fill('Photographs are missing')
  await page.getByRole('button', { name: 'Reject document' }).click()
  await expect(page.getByText('Rejected by Local user')).toBeVisible()
  await expect(page.getByText('Photographs are missing')).toBeVisible()

  await openDocument(page, 'purchase-order-88213.pdf')
  await page.getByRole('button', { name: 'Approve' }).click()
  await page.getByRole('button', { name: 'Reopen' }).click()
  await expect(page.getByRole('button', { name: 'Approve' })).toBeVisible()
})

test('the exported workbook holds the approved record and nothing else', async ({ page }) => {
  await page.goto('/exports')
  await page.getByLabel('Select Halden & Pryce Stationers LLC').check()
  await page.getByRole('radio', { name: /^Excel/ }).check()
  const [file] = await Promise.all([page.waitForEvent('download'), page.getByRole('button', { name: 'Export 1 record' }).click()])
  const sheets = JSON.parse(execFileSync(python, ['-I', '-c', READ_WORKBOOK, await file.path()], { encoding: 'utf8' })) as Record<string, unknown[][]>
  expect(Object.keys(sheets)).toHaveLength(3)

  const [documents, lines] = Object.values(sheets)
  const [header, ...records] = documents!
  expect(records).toHaveLength(1)
  const cell = (name: string) => records[0]![header!.indexOf(name)]
  expect(cell('Invoice number')).toBe('HP-20418')
  expect(cell('Payment terms')).toBe('30 days net')
  expect(cell('Total')).toBe(1571.36) // A number, not text.
  expect(cell('Currency')).toBe('USD')
  expect(JSON.stringify(lines)).toContain('Recycled copier paper, A4, 80 gsm (box of 5)')
  expect(JSON.stringify(sheets)).not.toContain('Marguerite Ostrander')
})

test('everything is still there after a restart', async ({ page, backend }) => {
  await backend.restart()
  await page.goto('/documents')
  await expect(page.getByText('1 to 4 of 4 documents')).toBeVisible()
  await openDocument(page, 'invoice-halden-pryce.pdf')
  await expect(page.getByRole('textbox', { name: 'Payment terms' })).toHaveValue('30 days net')
  await expect(page.getByText('Approved by Local user')).toBeVisible()
  await page.getByRole('tab', { name: 'History' }).click()
  await expect(page.getByText('Net 30 to 30 days net')).toBeVisible()
  await openDocument(page, 'claim-form-scan.pdf')
  await expect(page.getByText('Rejected by Local user')).toBeVisible()
})

test('a new document is read with the network blocked', async ({ page, backend }) => {
  test.skip(process.platform !== 'darwin', 'The network is blocked with sandbox-exec, which only macOS has.')
  expect(execFileSync('sandbox-exec', ['-p', LOCAL_ONLY, python, '-I', '-c', TRY_OUTSIDE], { encoding: 'utf8' }).trim()).toBe('refused by the system')
  await backend.restart({ offline: true })
  await upload(page, sample('receipt-cafe-marlowe.png'))
  await expect(page.getByText('Read as receipt')).toBeVisible({ timeout: 30_000 })
  await page.getByRole('link', { name: 'Review document' }).click()
  await expect(page.getByRole('textbox', { name: /^Total/ })).toHaveValue('20.80')
})
