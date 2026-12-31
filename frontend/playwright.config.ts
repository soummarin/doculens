import { defineConfig, devices } from '@playwright/test'

// The machines of GitHub are small. With four scans at once, one took over 30 seconds there.
const slow = Boolean(process.env.CI)

/**
 * Runs the built interface against a real API and a real worker. Each spec file gets a server
 * and an empty data folder of its own (see e2e/helpers.ts), so files can run side by side.
 */
export default defineConfig({
  testDir: './e2e',
  workers: slow ? 2 : 4,
  // Tests in one file build on each other's documents, so they stay in order.
  fullyParallel: false,
  timeout: slow ? 180_000 : 45_000,
  expect: { timeout: 10_000 },
  forbidOnly: slow,
  reporter: [['list']],
  use: {
    actionTimeout: 10_000,
    ...devices[process.env.DOCULENS_E2E_DEVICE ?? 'Desktop Chrome'],
    viewport: { width: 1440, height: 900 },
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
})
