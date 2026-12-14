/// <reference types="vitest/config" />
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";

// The dev server proxies /api to FastAPI so the SPA and API share one origin: the
// httpOnly guest-session cookie then works without CORS credentials.
export default defineConfig(({ mode }) => {
  // frontend/.env (see .env.example); a shell variable of the same name wins (E2E uses that).
  const env = loadEnv(mode, ".", "VITE_");
  return {
    plugins: [react(), tailwindcss()],
    server: {
      port: 5173,
      proxy: {
        "/api": {
          target: env.VITE_API_PROXY || "http://localhost:8000",
          changeOrigin: false,
        },
      },
    },
    test: {
      environment: "jsdom",
      include: ["src/**/*.test.{ts,tsx}"], // e2e/ belongs to Playwright
      setupFiles: ["./src/test/setup.ts"],
      globals: false,
    },
  };
});
