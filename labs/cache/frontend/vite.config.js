import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  base: "./",
  plugins: [react()],
  server: {
    proxy: {
      "/api": {
        target: process.env.CACHE_API_TARGET || "http://localhost:8000",
        changeOrigin: true,
      },
    },
  },
});
