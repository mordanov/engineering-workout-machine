import { defineConfig } from "@playwright/test";

const baseURL = "http://127.0.0.1:5184";

export default defineConfig({
  testDir: "./tests",
  use: { baseURL },
  projects: [
    { name: "desktop", use: { viewport: { width: 1280, height: 800 } } },
    { name: "mobile", use: { viewport: { width: 320, height: 760 } } },
  ],
  webServer: {
    command: "npm run dev -- --host 127.0.0.1 --port 5184 --strictPort",
    url: baseURL,
  },
});
