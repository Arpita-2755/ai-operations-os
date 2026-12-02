import { defineConfig } from "@playwright/test";

/** E2E runs against the LIVE deployment by default (override with E2E_BASE_URL). Video + screenshots are evidence. */
export default defineConfig({
  testDir: "./e2e",
  timeout: 180_000,
  expect: { timeout: 60_000 },
  retries: 1,
  workers: 1,
  reporter: [["list"], ["html", { open: "never", outputFolder: "playwright-report" }]],
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "https://aiops-web-dun.vercel.app",
    viewport: { width: 1440, height: 900 },
    video: "on",
    screenshot: "only-on-failure",
    trace: "retain-on-failure",
  },
});
