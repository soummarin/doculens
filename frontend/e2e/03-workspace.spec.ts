import { READING, expect, openDocument, sample, test, upload } from './helpers'

test.use({ workspace: 'workspace' })

test('a tilted scan is read by text recognition, with evidence on the page image', async ({ page, request }) => {
  const status = await (await request.get('/api/v1/system/status')).json()
  test.skip(status.ocr.status !== 'ok', 'Tesseract is not installed')
  await upload(page, sample('claim-form-scan.pdf'))
  await expect(page.getByText('Read as insurance claim')).toBeVisible({ timeout: READING })
  await page.getByRole('link', { name: 'Review document' }).click()
  await expect(page.getByRole('textbox', { name: /^Claim reference/ })).toHaveValue('OM-2026-004417')
  await page.getByRole('textbox', { name: 'Amount claimed' }).click()
  await expect(page.getByRole('button', { name: 'Evidence for Amount claimed', includeHidden: true }).first()).toBeVisible()
  await page.getByRole('tab', { name: 'Details' }).click()
  await expect(page.getByText('Read by text recognition (OCR)')).toBeVisible()
})

test('choosing a field on a later page turns to it', async ({ page }) => {
  await upload(page, sample('consulting-services-agreement.pdf'))
  await page.getByRole('link', { name: 'Review document' }).click()
  await expect(page.getByText('Page 1 of 2')).toBeVisible()
  await page.getByRole('button', { name: 'Next page' }).click()
  await expect(page.getByText('Page 2 of 2')).toBeVisible()
  await page.getByRole('textbox', { name: /^Title/ }).click()
  await expect(page.getByText('Page 1 of 2')).toBeVisible()
  await page.getByRole('button', { name: 'Zoom in' }).click()
  await expect(page.getByText('125%')).toBeVisible()
})

test('search, filters and sorting narrow the list', async ({ page }) => {
  await upload(page, [sample('purchase-order-88213.pdf'), sample('invoice-halden-pryce.pdf')])
  await expect(page.getByRole('link', { name: 'Review 2 documents' })).toBeVisible()
  await page.goto('/documents')
  await page.getByLabel('Search this list').fill('Norrvik')
  await expect(page.getByRole('row')).toHaveCount(2)
  await page.getByLabel('Type').selectOption('invoice')
  await expect(page.getByRole('heading', { name: 'No documents match these filters' })).toBeVisible()
  await page.getByRole('button', { name: 'Clear filters' }).click()
  await page.getByLabel('Status').selectOption('needs_review')
  await expect(page.getByRole('row', { name: /purchase-order-88213\.pdf/ })).toBeVisible()
  await expect(page).toHaveURL(/status=needs_review/)
  await page.getByRole('button', { name: 'Clear' }).click()
  await page.getByRole('button', { name: 'Document', exact: true }).click()
  await expect(page.getByRole('columnheader', { name: 'Document', exact: true })).toHaveAttribute('aria-sort', 'ascending')
})

test('preview, download and delete from the list', async ({ page }) => {
  await page.goto('/documents?q=purchase-order')
  await page.getByRole('button', { name: 'Preview purchase-order-88213.pdf' }).click()
  await expect(page.getByRole('img', { name: 'Page 1 of purchase-order-88213.pdf' })).toBeVisible()
  const [original] = await Promise.all([page.waitForEvent('download'), page.getByRole('button', { name: 'Download original' }).click()])
  expect(original.suggestedFilename()).toBe('purchase-order-88213.pdf')
  await page.getByRole('button', { name: 'Close' }).click()

  await page.getByLabel('Select every document on this page').check()
  await page.getByRole('region', { name: 'Selected documents' }).getByRole('button', { name: 'Delete' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Delete document' }).click()
  await expect(page.getByText('Deleted 1 document')).toBeVisible()
  await expect(page.getByRole('heading', { name: 'No documents match these filters' })).toBeVisible()
})

test('settings change how documents are shown', async ({ page }) => {
  await page.goto('/settings/general')
  await page.getByLabel('Your name').fill('Amina')
  await page.getByLabel('Date format').selectOption('YYYY-MM-DD')
  await page.getByRole('button', { name: 'Save changes' }).click()
  await expect(page.getByText('Settings saved')).toBeVisible()
  await openDocument(page, 'invoice-halden-pryce.pdf')
  await expect(page.getByRole('textbox', { name: /^Invoice date/ })).toHaveValue('2026-03-04')
  await page.goto('/settings/general')
  await expect(page.getByLabel('Your name')).toHaveValue('Amina')
})

test('system status reports what is really there', async ({ page, request }) => {
  const status = await (await request.get('/api/v1/system/status')).json()
  await page.goto('/settings/system')
  await expect(page.getByRole('listitem').filter({ hasText: 'Text recognition' })).toContainText(status.ocr.summary)
  await expect(page.getByRole('listitem').filter({ hasText: 'Document processing' })).toContainText('Running')
  await expect(page.getByRole('listitem').filter({ hasText: 'Database' })).toContainText('SQLite is connected')
})

test('the API reference opens without contacting another server', async ({ page }) => {
  await page.goto('/api/docs/')
  await expect(page.getByRole('heading', { name: /DocuLens API/ })).toBeVisible()
  await expect(page.getByText('Upload one or more documents')).toBeVisible()
})
