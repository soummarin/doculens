import { expect, sample, test, upload } from './helpers'

test.use({ workspace: 'clear' })

test('clearing the workspace needs its name and removes every document', async ({ page, request }) => {
  await upload(page, sample('invoice-halden-pryce.pdf'))
  await expect(page.getByText('Read as invoice')).toBeVisible()
  await page.goto('/settings/privacy')
  await page.getByRole('button', { name: 'Clear workspace' }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByRole('button', { name: 'Clear workspace' })).toBeDisabled()
  await dialog.getByRole('textbox').fill('My workspace')
  await dialog.getByRole('button', { name: 'Clear workspace' }).click()
  await expect(page.getByText(/^Workspace cleared/)).toBeVisible()
  expect((await (await request.get('/api/v1/documents')).json()).total).toBe(0)
  const { storage } = await (await request.get('/api/v1/system/status')).json()
  expect([storage.originals_bytes, storage.derived_bytes]).toEqual([0, 0])
})
