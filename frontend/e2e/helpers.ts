import { spawn } from 'node:child_process'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { test as base, expect, type Page } from '@playwright/test'

const here = path.dirname(fileURLToPath(import.meta.url))
export const sample = (name: string) => path.join(here, '..', '..', 'samples', 'documents', name)

/** How long a document may take to be read. The machines of GitHub need longer for scans. */
export const READING = process.env.CI ? 150_000 : 30_000

type Backend = { url: string; restart: (options?: { offline?: boolean }) => Promise<void> }

/** Every test fails on a console error, a crash, or a request that leaves this computer. */
export const test = base.extend<{ guard: { allow: (pattern: RegExp) => void } }, { workspace: string; backend: Backend; server: string }>({
  // Files that name a different workspace never share a server. Every spec file names its own.
  workspace: ['shared', { scope: 'worker', option: true }],
  backend: [
    async ({ workspace }, provide, { workerIndex }) => {
      const port = Number(process.env.DOCULENS_E2E_PORT ?? 8100) + workerIndex
      const url = `http://127.0.0.1:${port}`
      const start = async (flags: string[]) => {
        const running = spawn('node', [path.join(here, 'serve.mjs'), String(port), workspace, ...flags], { stdio: ['ignore', 'ignore', 'inherit'] })
        const deadline = Date.now() + 30_000
        while (
          !(await fetch(`${url}/api/v1/health/ready`).then(
            (reply) => reply.ok,
            () => false,
          ))
        ) {
          if (Date.now() > deadline || running.exitCode !== null) throw new Error('The test server did not start')
          await new Promise((resolve) => setTimeout(resolve, 200))
        }
        return running
      }
      const stop = async () => {
        const ended = new Promise((resolve) => running.once('exit', resolve))
        running.kill('SIGTERM')
        await ended
      }
      let running = await start([])
      await provide({
        url,
        restart: async ({ offline = false } = {}) => {
          await stop()
          running = await start(['--keep', ...(offline ? ['--offline'] : [])])
        },
      })
      await stop()
    },
    { scope: 'worker', timeout: 40_000 },
  ],
  server: [async ({ backend }, provide) => provide(backend.url), { scope: 'worker' }],
  baseURL: async ({ server }, provide) => provide(server),
  guard: [
    async ({ page, baseURL }, provide) => {
      const problems: string[] = []
      const allowed: RegExp[] = []
      page.on('pageerror', (error) => problems.push(`crash: ${error.message}`))
      page.on('console', (message) => message.type() === 'error' && problems.push(`console: ${message.text()}`))
      page.on('request', (request) => {
        const url = request.url()
        if (!url.startsWith(baseURL!) && !/^(data|blob):/.test(url)) problems.push(`request to another host: ${url}`)
      })
      await provide({ allow: (pattern) => allowed.push(pattern) })
      expect(problems.filter((problem) => !allowed.some((pattern) => pattern.test(problem)))).toEqual([])
    },
    { auto: true },
  ],
})

export { expect }

export async function upload(page: Page, files: Parameters<ReturnType<Page['getByLabel']>['setInputFiles']>[0]) {
  await page.goto('/upload')
  await page.getByLabel('Choose files').setInputFiles(files)
  await page.getByRole('button', { name: /^Upload \d+ files?$/ }).click()
}

export async function openDocument(page: Page, filename: string) {
  // Leaving a page while a font is loading cancels the download, and Firefox reports that as an error.
  await page.evaluate(async () => void (await document.fonts.ready))
  await page.goto(`/documents?q=${encodeURIComponent(filename)}`)
  await page
    .getByRole('row', { name: new RegExp(filename.replaceAll('.', '\\.')) })
    .getByRole('link')
    .first()
    .click()
  await expect(page.getByRole('heading', { level: 1, name: filename })).toBeVisible()
}
