import { readFile } from 'node:fs/promises'
import { expect, openDocument, sample, test } from './helpers'

test.describe.configure({ mode: 'serial' })

test.use({ workspace: 'journey' })

test('an empty workspace says how to begin', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'Turn documents into decisions' })).toBeVisible()
  await page.goto('/documents')
  await expect(page.getByRole('heading', { name: 'No documents yet' })).toBeVisible()
  await page.goto('/exports')
  await expect(page.getByRole('heading', { name: 'No approved records yet' })).toBeVisible()
})

test('upload, read, correct, approve and export an invoice', async ({ page }) => {
  // Open the application and go to Documents.
  await page.goto('/')
  await page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'Documents' }).click()
  await page.getByRole('main').getByRole('link', { name: 'Upload documents' }).first().click()

  // Upload a sample invoice and wait until it has been read.
  await page.getByLabel('Choose files').setInputFiles(sample('invoice-halden-pryce.pdf'))
  await expect(page.getByText('Ready to upload')).toBeVisible()
  await page.getByRole('button', { name: 'Upload 1 file' }).click()
  await expect(page.getByText('Read as invoice')).toBeVisible()

  // Open the review and check what was extracted.
  await page.getByRole('link', { name: 'Review document' }).click()
  await expect(page.getByRole('textbox', { name: /^Invoice number/ })).toHaveValue('HP-20418')
  await expect(page.getByRole('textbox', { name: /^Invoice date/ })).toHaveValue('04/03/2026')
  await expect(page.getByRole('textbox', { name: 'Vendor', exact: true })).toHaveValue('Halden & Pryce Stationers LLC')
  await expect(page.getByRole('combobox', { name: /^Currency/ })).toHaveValue('USD')
  const total = page.getByRole('textbox', { name: /^Total/ })
  await expect(total).toHaveValue('1,571.36')
  await expect(page.getByLabel('Description, line 1')).toHaveValue('Recycled copier paper, A4, 80 gsm (box of 5)')

  // Choosing a field highlights the words it came from.
  await total.click()
  await expect(page.getByRole('blockquote')).toContainText('1,571.36')
  await expect(page.getByRole('button', { name: 'Evidence for Total', includeHidden: true }).first()).toBeVisible()

  // Correct a field and save.
  const terms = page.getByRole('textbox', { name: 'Payment terms' })
  await expect(terms).toHaveValue('Net 30')
  await terms.fill('Net 30 days')
  await expect(page.getByText('1 unsaved change')).toBeVisible()
  await page.getByRole('button', { name: 'Save', exact: true }).click()
  await expect(page.getByText('Saved 1 change')).toBeVisible()
  await page.reload()
  await expect(terms).toHaveValue('Net 30 days')

  // Approve.
  await page.getByRole('button', { name: 'Approve' }).click()
  await expect(page.getByText('Approved by Local user')).toBeVisible()
  await expect(terms).toHaveAttribute('readonly')

  // The correction and the decision are in the history.
  await page.getByRole('tab', { name: 'History' }).click()
  await expect(page.getByText('Net 30 to Net 30 days')).toBeVisible()
  await expect(page.getByText('Local user approved this document')).toBeVisible()

  // Export the approved record and check the file itself.
  await page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'Exports' }).click()
  await page.getByLabel('Select Halden & Pryce Stationers LLC').check()
  await page.getByRole('radio', { name: /^CSV/ }).check()
  const csv = await saved(page, page.getByRole('button', { name: 'Export 1 record' }))
  expect(csv.name).toMatch(/\.csv$/)
  const [header, row, ...rest] = parseCsv(csv.bytes.toString('utf8'))
  const cell = (name: string) => row![header!.indexOf(name)]
  expect(rest).toEqual([])
  expect(cell('File')).toBe('invoice-halden-pryce.pdf')
  expect(cell('Invoice number')).toBe('HP-20418')
  expect(cell('Invoice date')).toBe('2026-03-04')
  expect(cell('Payment terms')).toBe('Net 30 days')
  expect(cell('Total')).toBe('1571.36')
  expect(cell('Vendor address')).toContain('418 Larkspur Avenue')

  await page.getByRole('radio', { name: /^JSON/ }).check()
  const json = await saved(page, page.getByRole('button', { name: 'Export 1 record' }))
  const record = JSON.parse(json.bytes.toString('utf8')).documents[0]
  expect(JSON.stringify(record)).toContain('Net 30 days')
  expect(JSON.stringify(record)).toContain('1571.36')

  await page.getByRole('radio', { name: /^Excel/ }).check()
  const xlsx = await saved(page, page.getByRole('button', { name: 'Export 1 record' }))
  expect(xlsx.name).toMatch(/\.xlsx$/)
  expect(xlsx.bytes.subarray(0, 2).toString()).toBe('PK')

  // The overview counts it.
  await page.goto('/')
  await expect(page.getByRole('link', { name: '1 Approved', exact: true })).toBeVisible()
})

test('a mismatch is pointed out, and a missing required field must be acknowledged', async ({ page, guard }) => {
  guard.allow(/409/)
  await page.goto('/upload')
  await page.getByLabel('Choose files').setInputFiles(sample('invoice-tessellate-7731.pdf'))
  await page.getByRole('button', { name: 'Upload 1 file' }).click()
  await page.getByRole('link', { name: 'Review document' }).click()
  await expect(page.getByRole('region', { name: 'Validation' })).toContainText('is 2,550.00, but the total is 2,505.00')

  await page.getByRole('textbox', { name: /^Invoice number/ }).fill('')
  await page.getByRole('button', { name: 'Save and approve' }).click()
  const dialog = page.getByRole('dialog', { name: 'Approve with problems open?' })
  await expect(dialog).toContainText('Invoice number is missing.')
  await dialog.getByRole('button', { name: 'Keep reviewing' }).click()

  await page.getByRole('button', { name: 'Reject' }).click()
  await page.getByLabel('Reason').fill('Total does not match the lines')
  await page.getByRole('button', { name: 'Reject document' }).click()
  await expect(page.getByText('Rejected by Local user')).toBeVisible()
  await page.getByRole('button', { name: 'Reopen' }).click()
  await expect(page.getByRole('button', { name: 'Approve' })).toBeVisible()
})

test('unsaved edits are not lost by accident', async ({ page }) => {
  await openDocument(page, 'invoice-tessellate-7731.pdf')
  await page.getByRole('textbox', { name: /^Invoice number/ }).fill('7731-B')
  await page.getByRole('link', { name: 'Back to the review list' }).click()
  await page.getByRole('button', { name: 'Keep editing' }).click()
  await page.keyboard.press('ControlOrMeta+s')
  await expect(page.getByText('Saved 1 change')).toBeVisible()
  await page.getByRole('link', { name: 'Back to the review list' }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'Review' })).toBeVisible()
})

async function saved(page: import('@playwright/test').Page, button: import('@playwright/test').Locator) {
  const [file] = await Promise.all([page.waitForEvent('download'), button.click()])
  return { name: file.suggestedFilename(), bytes: await readFile(await file.path()) }
}

/** Reads quoted cells, which may hold commas and line breaks. */
function parseCsv(text: string) {
  const rows: string[][] = [[]]
  for (const [, quoted, plain, end] of text.replace(/^\uFEFF/, '').matchAll(/(?:"((?:[^"]|"")*)"|([^",\r\n]*))(,|\r?\n|$)/g)) {
    rows.at(-1)!.push(quoted?.replaceAll('""', '"') ?? plain ?? '')
    if (end !== ',') rows.push([])
  }
  return rows.filter((cells) => cells.some(Boolean))
}
