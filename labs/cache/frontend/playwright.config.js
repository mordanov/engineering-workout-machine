import { defineConfig } from "@playwright/test";

const backend = "http://127.0.0.1:18085";
const frontend = "http://127.0.0.1:15175";

export default defineConfig({
  testDir: "./tests",
  use: { baseURL: frontend },
  projects: [
    { name: "narrow", use: { viewport: { width: 360, height: 800 } } },
    { name: "wide", use: { viewport: { width: 1440, height: 900 } } },
  ],
  webServer: [
    {
      command: "python -B -m uvicorn app.main:app --app-dir ../backend --port 18085",
      url: `${backend}/api/health`,
    },
    {
      command: "npm run dev -- --host 127.0.0.1 --port 15175 --strictPort",
      env: { CACHE_API_TARGET: backend },
      url: frontend,
    },
  ],
});
