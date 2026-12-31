import AxeBuilder from '@axe-core/playwright'
import { READING, expect, openDocument, test } from './helpers'

const PAGES = [
  '/',
  '/documents',
  '/upload',
  '/review',
  '/analytics',
  '/exports',
  '/settings/general',
  '/settings/processing',
  '/settings/privacy',
  '/settings/system',
]

const scan = async (page: import('@playwright/test').Page) => {
  const { violations } = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze()
  return violations.map((item) => `${item.id}: ${item.nodes.map((node) => node.target.join(' ')).join(' | ')}`)
}

test.use({ workspace: 'accessibility' })

test.beforeAll(async ({ server }) => {
  // The scan means little on empty pages, so the workspace is filled first.
  await fetch(`${server}/api/v1/documents/samples`, { method: 'POST' })
  await expect
    .poll(async () => (await (await fetch(`${server}/api/v1/dashboard`)).json()).totals.needs_review, { timeout: READING })
    .toBeGreaterThan(5)
  const { items } = await (await fetch(`${server}/api/v1/documents?q=halden`)).json()
  await fetch(`${server}/api/v1/review/${items[0].id}/approve`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: '{"acknowledge_issues": false}',
  })
})

for (const path of PAGES) {
  test(`${path} has no detectable accessibility problems`, async ({ page }) => {
    await page.goto(path)
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
    await page.waitForLoadState('networkidle')
    expect(await scan(page)).toEqual([])
  })
}

test('the review workspace has no detectable accessibility problems', async ({ page }) => {
  await openDocument(page, 'invoice-tessellate-7731.pdf')
  await page.getByRole('textbox', { name: /^Total/ }).click()
  await page.waitForLoadState('networkidle')
  expect(await scan(page)).toEqual([])
})

test('the main pages fit a phone without sideways scrolling', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 })
  for (const path of PAGES) {
    await page.goto(path)
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth), path).toBeLessThanOrEqual(0)
  }
})

test('the review can be reached and used with the keyboard alone', async ({ page }) => {
  await page.goto('/review')
  await expect(page.getByRole('link', { name: 'Start reviewing' })).toBeVisible() // Tab has nowhere to go until the list is there.
  await page.keyboard.press('Tab')
  await expect(page.getByRole('link', { name: 'Skip to content' })).toBeFocused()
  await page.keyboard.press('Enter')
  await page.keyboard.press('Tab')
  await expect(page.getByRole('link', { name: 'Start reviewing' })).toBeFocused()
  await page.keyboard.press('Enter')
  await expect(page.getByRole('tab', { name: 'Fields' })).toBeVisible()
  await page.getByRole('tab', { name: 'Fields' }).focus()
  await page.keyboard.press('ArrowRight')
  await expect(page.getByRole('tab', { name: 'Text' })).toHaveAttribute('aria-selected', 'true')
})

test('dialogs take the focus, keep it, and give it back', async ({ page }) => {
  await openDocument(page, 'claim-form-scan.pdf')
  const reject = page.getByRole('button', { name: 'Reject' })
  for (const leave of ['Escape', 'Cancel']) {
    await reject.focus()
    await page.keyboard.press('Enter')
    const dialog = page.getByRole('dialog')
    await expect(dialog).toBeVisible()
    for (let step = 0; step < 8; step++) {
      await page.keyboard.press('Tab')
      const outside = await page.evaluate(() => document.activeElement !== document.body && !document.activeElement?.closest('dialog'))
      expect(outside).toBe(false)
    }
    if (leave === 'Escape') await page.keyboard.press('Escape')
    else await dialog.getByRole('button', { name: 'Cancel' }).click()
    await expect(dialog).toBeHidden()
    await expect(reject).toBeFocused()
  }
})

test('a field is read with its label, its problem, its confidence and its source', async ({ page }) => {
  await openDocument(page, 'invoice-tessellate-7731.pdf')
  const total = page.getByRole('textbox', { name: 'Total', exact: true })
  await total.focus()
  await expect(total).toHaveAttribute('aria-required', 'true')
  await expect(total).toHaveAccessibleDescription(/but the total is 2,505\.00.*Medium confidence, \d+%.*Read from page 1/s)
})

test('counts and shares are read as separate numbers', async ({ page }) => {
  await page.goto('/analytics')
  await expect(page.getByRole('link', { name: /^Invoices 4\s?, 50%$/ })).toBeVisible()
})

test('nothing is cut off at 320 pixels, the width of a page enlarged to 400%', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 640 })
  for (const path of PAGES) {
    await page.goto(path)
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth), path).toBeLessThanOrEqual(0)
  }
  await openDocument(page, 'invoice-tessellate-7731.pdf')
  expect((await page.getByLabel('Description, line 1').boundingBox())!.width).toBeGreaterThan(120)
})

test('animations stop for people who ask for less motion', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await openDocument(page, 'claim-form-scan.pdf')
  await page.getByRole('button', { name: 'Reject' }).click()
  const longest = await page
    .getByRole('dialog')
    .evaluate((dialog) => Math.max(...dialog.getAnimations().map((one) => Number(one.effect?.getTiming().duration)), 0))
  expect(longest).toBeLessThanOrEqual(10)
})
