// Takes the pictures in docs/screenshots from the running application, always in the same state:
// the eight fictional samples, read by DocuLens, three of them approved. Run: ./doculens screenshots
import { spawn } from 'node:child_process'
import { mkdirSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { chromium } from '@playwright/test'

const here = path.dirname(fileURLToPath(import.meta.url))
const target = path.resolve(process.argv[2] ?? path.join(here, '..', '..', 'docs', 'screenshots'))
const widths = (process.argv[3] ?? '').split(',').filter(Boolean).map(Number)
const port = 8190
const api = `http://127.0.0.1:${port}/api/v1`
const APPROVED = ['invoice-halden-pryce.pdf', 'facture-atelier-corbeau.pdf', 'purchase-order-88213.pdf']

const wait = async (what, check, seconds = 90) => {
  for (const end = Date.now() + seconds * 1000; Date.now() < end; await new Promise((done) => setTimeout(done, 250))) {
    if (await check().catch(() => false)) return
  }
  throw new Error(`Gave up waiting for ${what}`)
}
const get = async (address) => (await fetch(api + address)).json()
const post = async (address, body) => {
  const reply = await fetch(api + address, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body ?? {}) })
  if (!reply.ok) throw new Error(`${address}: ${reply.status} ${await reply.text()}`)
}

mkdirSync(target, { recursive: true })
const server = spawn('node', [path.join(here, 'serve.mjs'), String(port), 'screenshots'], {
  stdio: ['ignore', 'ignore', 'inherit'],
  // Pictures must not depend on what else is installed on this computer.
  env: { ...process.env, DOCULENS_PHOTO_OCR: 'off', DOCULENS_LOG_LEVEL: 'ERROR' },
})
const browser = await chromium.launch()
try {
  await wait('the server', async () => (await fetch(`${api}/health/ready`)).ok, 30)
  await post('/documents/samples')
  const open = async () => (await get('/documents?status=queued&status=processing')).total
  await wait('the documents', async () => (await open()) === 0)
  const documents = Object.fromEntries((await get('/documents?page_size=50')).items.map((item) => [item.filename, item.id]))
  for (const name of APPROVED) await post(`/review/${documents[name]}/approve`, { acknowledge_issues: true })

  const review = (name) => `/review/${documents[name]}`
  const pages = [
    ['overview', '/'],
    ['documents', '/documents'],
    ['upload', '/upload', 'files'],
    ['review-invoice', review('invoice-tessellate-7731.pdf'), 'field:Total'],
    ['review-arabic', review('invoice-al-waha.tiff'), 'field:Total'],
    ['review-claim', review('claim-form-scan.pdf'), 'field:Amount claimed'],
    ['analytics', '/analytics'],
    ['exports', '/exports', 'select'],
    ['settings', '/settings'],
  ]
  const shoot = async (width, height, only, name = (page) => `${page}.jpg`, full = false) => {
    const context = await browser.newContext({ viewport: { width, height }, deviceScaleFactor: width < 600 ? 2 : 1.5, reducedMotion: 'reduce' })
    const page = await context.newPage()
    for (const [title, address, action] of pages.filter(([title]) => !only || only.includes(title))) {
      await page.goto(`http://127.0.0.1:${port}${address}`)
      await page.waitForLoadState('networkidle')
      if (action === 'files') {
        const samples = ['invoice-halden-pryce.pdf', 'receipt-cafe-marlowe.png', 'claim-form-scan.pdf']
        await page.getByLabel('Choose files').setInputFiles(samples.map((file) => path.join(here, '..', '..', 'samples', 'documents', file)))
      }
      if (action === 'select') await page.getByRole('checkbox').first().check()
      if (action?.startsWith('field:'))
        await page
          .getByLabel(new RegExp(`^${action.slice(6)}\\W*$`))
          .first()
          .focus()
      await page.waitForTimeout(500)
      await page.screenshot({ path: path.join(target, name(title)), type: 'jpeg', quality: 86, fullPage: full })
    }
    await context.close()
  }
  if (widths.length) {
    for (const width of widths) await shoot(width, width < 600 ? 844 : width < 1000 ? 1100 : 900, null, (page) => `${page}-${width}.jpg`, true)
  } else {
    await shoot(1440, 900)
    await shoot(390, 844, ['overview', 'review-invoice'], (page) => `mobile-${page}.jpg`)
  }
  console.log(`Pictures written to ${target}`)
} finally {
  await browser.close()
  server.kill('SIGTERM')
}
