import { READING, expect, openDocument, sample, test, upload } from './helpers'

// Follows docs/DEMO_SCRIPT.md step by step, so that the script cannot fall behind the application.
test.describe.configure({ mode: 'serial' })
test.use({ workspace: 'demo-script' })

test.beforeAll(async ({ server }) => {
  const load = () => fetch(`${server}/api/v1/documents/samples`, { method: 'POST' }).then((reply) => reply.json())
  expect((await load()).added).toBe(8)
  expect(await load()).toMatchObject({ added: 0, already_present: 8 })
  await expect.poll(async () => (await (await fetch(`${server}/api/v1/dashboard`)).json()).totals.needs_review, { timeout: READING }).toBe(8)
})

test('minute 1: eight documents wait, and an amount finds its invoice', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('link', { name: '8 Documents', exact: true })).toBeVisible()
  await expect(page.getByRole('link', { name: '8 Needs review', exact: true })).toBeVisible()
  await page.goto('/documents')
  await page.getByRole('searchbox', { name: 'Search this list' }).fill('$1,571.36')
  await expect(page.getByText('1 to 1 of 1 document')).toBeVisible()
})

test('minute 2: the invoice is deleted, uploaded and read again', async ({ page }) => {
  await page.goto('/documents?q=halden')
  await page.getByRole('button', { name: 'Actions for invoice-halden-pryce.pdf' }).click()
  await page.getByRole('menuitem', { name: 'Delete' }).click()
  await page
    .getByRole('dialog')
    .getByRole('button', { name: /^Delete/ })
    .click()
  await expect(page.getByRole('link', { name: 'Halden & Pryce Stationers LLC' })).toBeHidden()

  await upload(page, sample('invoice-halden-pryce.pdf'))
  await expect(page.getByText('Read as invoice')).toBeVisible()
  await page.getByRole('link', { name: 'Review document' }).click()
  await expect(page.getByRole('textbox', { name: 'Invoice number' })).toHaveValue('HP-20418')
  await expect(page.getByRole('textbox', { name: 'Total', exact: true })).toHaveValue('1,571.36')
  await expect(page.getByLabel(/^Description, line/)).toHaveCount(4)
})

test('minute 3: evidence, the reasons for a score, and a correction', async ({ page }) => {
  await openDocument(page, 'invoice-halden-pryce.pdf')
  await page.getByRole('textbox', { name: 'Total', exact: true }).click()
  await expect(page.getByRole('blockquote')).toContainText('1,571.36')
  await page.getByText('How this score was reached').click()
  const reasons = await page.locator('details[open] li, details[open] dd').allInnerTexts()
  expect(reasons.length).toBeGreaterThan(1)
  await page.getByRole('textbox', { name: 'Payment terms' }).fill('Net 30 days')
  await page.getByRole('button', { name: 'Save', exact: true }).click()
  await page.getByRole('tab', { name: 'History' }).click()
  await expect(page.getByText('Net 30 to Net 30 days')).toBeVisible()
})

test('minute 4: Arabic, and a total that does not add up', async ({ page }) => {
  await openDocument(page, 'invoice-al-waha.tiff')
  await page.getByRole('textbox', { name: 'Vendor', exact: true }).click()
  await expect(page.getByRole('blockquote')).toContainText('شركة الواحة')
  await openDocument(page, 'invoice-tessellate-7731.pdf')
  await expect(page.getByRole('region', { name: 'Validation' })).toContainText('is 2,550.00, but the total is 2,505.00')
})

test('minute 5: approve and export a workbook', async ({ page }) => {
  await openDocument(page, 'invoice-halden-pryce.pdf')
  await page.getByRole('button', { name: 'Approve' }).click()
  await expect(page.getByText('Approved by Local user')).toBeVisible()
  await page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'Exports' }).click()
  await expect(page.getByRole('radio', { name: /^Excel/ })).toBeChecked()
  await page.getByLabel('Select Halden & Pryce Stationers LLC').check()
  const [file] = await Promise.all([page.waitForEvent('download'), page.getByRole('button', { name: 'Export 1 record' }).click()])
  expect(file.suggestedFilename()).toMatch(/\.xlsx$/)
})
