import { defineConfig } from '@playwright/test';

// Uses the installed Microsoft Edge (or Chrome with B5_CHANNEL=chrome); no browser download.
const channel = process.env.B5_CHANNEL ?? 'msedge';

export default defineConfig({
  testDir: 'bench',
  timeout: 150 * 60 * 1000,
  workers: 1,
  fullyParallel: false,
  reporter: [['list']],
  use: {
    channel,
    headless: true,
    baseURL: 'http://127.0.0.1:4175',
    trace: 'off',
    video: 'off',
    screenshot: 'off',
    launchOptions: {
      args: ['--js-flags=--expose-gc', '--enable-blink-features=ForceEagerMeasureMemory', '--enable-unsafe-webgpu'],
    },
  },
  webServer: {
    command: 'npx vite preview --port 4175 --strictPort --host 127.0.0.1',
    url: 'http://127.0.0.1:4175/bench.html',
    reuseExistingServer: false,
    timeout: 60 * 1000,
  },
});
