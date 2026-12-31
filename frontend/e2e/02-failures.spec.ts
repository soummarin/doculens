import { readFile } from 'node:fs/promises'
import { READING, expect, openDocument, sample, test, upload } from './helpers'

/** The smallest valid PDF with one empty page. */
const BLANK = Buffer.from(
  '%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]>>endobj\nxref\n0 4\n0000000000 65535 f \n0000000009 00000 n \n0000000052 00000 n \n0000000101 00000 n \ntrailer<</Size 4/Root 1 0 R>>\nstartxref\n164\n%%EOF\n',
)

test.use({ workspace: 'failures' })

test('files that are not documents are refused with a reason, and the good one still goes through', async ({ page, guard }) => {
  guard.allow(/422/)
  await upload(page, [
    { name: 'letter.pdf', mimeType: 'application/pdf', buffer: Buffer.from('This is plain text.') },
    { name: 'notes.docx', mimeType: 'application/octet-stream', buffer: Buffer.from('PK') },
    { name: 'order.pdf', mimeType: 'application/pdf', buffer: await readFile(sample('purchase-order-88213.pdf')) },
  ])
  await expect(page.getByText('This file is named like a PDF but its contents are something else.')).toBeVisible()
  await expect(page.getByText('DOCX files are not supported. Upload a PDF, PNG, JPG or TIFF.')).toBeVisible()
  await expect(page.getByText('Read as purchase order')).toBeVisible()
})

test('the same file twice is caught', async ({ page, guard }) => {
  guard.allow(/422/)
  await upload(page, sample('invoice-halden-pryce.pdf'))
  await expect(page.getByText('Read as invoice')).toBeVisible()
  await upload(page, sample('invoice-halden-pryce.pdf'))
  await expect(page.getByRole('alert')).toContainText('already in the workspace')
  await page.getByRole('link', { name: 'Open the existing one' }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'invoice-halden-pryce.pdf' })).toBeVisible()
})

test('a page with nothing on it fails visibly, and another attempt is recorded', async ({ page }) => {
  await upload(page, { name: 'blank.pdf', mimeType: 'application/pdf', buffer: BLANK })
  await expect(page.getByRole('link', { name: 'Failed' })).toBeVisible({ timeout: READING })
  await openDocument(page, 'blank.pdf')
  await expect(page.getByRole('heading', { name: 'This document could not be processed' })).toBeVisible()
  await expect(page.getByRole('region', { name: 'Processing attempts' }).getByRole('row')).toHaveCount(2)
  await page.getByRole('button', { name: 'Process again' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Process again' }).click()
  await expect(page.getByRole('region', { name: 'Processing attempts' }).getByRole('row')).toHaveCount(3, { timeout: READING })
})

test('a stopped server is explained, and the page recovers', async ({ page, guard }) => {
  guard.allow(/ERR_|Failed to load resource/)
  await page.route('**/api/v1/analytics**', (route) => route.abort())
  await page.goto('/analytics')
  await expect(page.getByText('DocuLens is not responding.')).toBeVisible()
  await page.unroute('**/api/v1/analytics**')
  await page.getByRole('button', { name: 'Try again' }).click()
  await expect(page.getByText('Failure rate')).toBeVisible()
})
