import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  use: {
    baseURL: process.env.BASE_URL || "http://127.0.0.1:8001",
    browserName: "chromium",
    trace: "retain-on-failure",
    // Optional: reuse an already-installed Chromium instead of downloading
    // (set PW_CHROMIUM to its executable path). Default: Playwright's own build.
    launchOptions: process.env.PW_CHROMIUM
      ? { executablePath: process.env.PW_CHROMIUM }
      : {},
  },
  reporter: [
    ["list"],
    ["html", { outputFolder: "../demo/playwright-report", open: "never" }],
  ],
});
