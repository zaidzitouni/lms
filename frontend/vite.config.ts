import { fileURLToPath } from "node:url";

import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// The address of the FastAPI server during development.
const API_TARGET = process.env.LMS_API_URL ?? "http://localhost:8000";

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) },
  },
  server: {
    port: 5173,
    strictPort: true, // FRONTEND_URL in .env names this port: never pick another
    proxy: {
      // The browser only ever talks to http://localhost:5173. Requests to
      // /api are forwarded to FastAPI, so pages and API share one origin:
      // cookies are first-party and no CORS configuration is needed.
      "/api": { target: API_TARGET },
    },
  },
  preview: { port: 5173, strictPort: true, proxy: { "/api": { target: API_TARGET } } },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    css: { modules: { classNameStrategy: "non-scoped" } },
    restoreMocks: true,
  },
});
