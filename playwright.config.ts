import { defineConfig } from '@playwright/test';
export default defineConfig({
  testDir: 'browser',
  workers: 1,
  timeout: 45000,
  use: { baseURL: process.env.PULSE_BROWSER_URL || 'http://127.0.0.1:8771', browserName: 'chromium',
         viewport: { width: 1440, height: 900 } },
});
