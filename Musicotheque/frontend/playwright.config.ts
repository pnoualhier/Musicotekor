import { defineConfig } from '@playwright/test';

const port = Number(process.env.E2E_PORT ?? 18765);

// End-to-end tests: real backend (virtual audio engine, temporary folders, synthetic music) and real
// browser. The built interface is tested: run `npm run build` first, or set E2E_DIST.
export default defineConfig({
  testDir: 'e2e',
  outputDir: process.env.E2E_OUTPUT ?? 'test-results',
  workers: 1, // one backend, one player
  forbidOnly: Boolean(process.env.CI),
  reporter: process.env.CI ? [['list'], ['junit', { outputFile: 'playwright-report.xml' }]] : 'list',
  timeout: 20_000,
  expect: { timeout: 6_000 },
  use: {
    baseURL: `http://127.0.0.1:${port}`,
    viewport: { width: 1360, height: 850 },
    trace: 'retain-on-failure',
    acceptDownloads: true,
  },
  webServer: {
    command: `${process.env.E2E_PYTHON ?? '../.venv/bin/python'} ../scripts/e2e_server.py`,
    url: `http://127.0.0.1:${port}/api/health`,
    env: { E2E_PORT: String(port) },
    gracefulShutdown: { signal: 'SIGTERM', timeout: 5_000 },
    timeout: 60_000,
    // Never test against something already running on this port.
    reuseExistingServer: false,
  },
});
