import { defineConfig } from "@playwright/test";

const baseURL = "http://127.0.0.1:5186";

export default defineConfig({
  testDir: "./tests",
  use: { baseURL, timezoneId: "UTC" },
  projects: [
    { name: "wide", use: { viewport: { width: 1440, height: 900 } } },
    { name: "mobile", use: { viewport: { width: 320, height: 760 } } },
  ],
  webServer: {
    command: "npm run dev -- --host 127.0.0.1 --port 5186 --strictPort",
    url: baseURL,
  },
});
