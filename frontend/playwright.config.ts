import { defineConfig, devices } from "@playwright/test";

// Browser end-to-end tests against the real stack: FastAPI + PostgreSQL + Redis, with the
// offline scripted LLM (LLM_SCRIPTED=true) so runs are deterministic and cost nothing.
// Needs `docker compose up -d postgres redis`. Separate ports/DB from the dev servers.
const API_PORT = 8010;
const WEB_PORT = 5174;
const DB = process.env.E2E_DATABASE_URL ?? "postgresql+asyncpg://uap:uap@localhost:5433/uap_e2e";
const REDIS = process.env.E2E_REDIS_URL ?? "redis://localhost:6380/14";
const python = process.env.E2E_PYTHON ?? ".venv/bin/python";

export default defineConfig({
  testDir: "./e2e",
  timeout: 30_000,
  expect: { timeout: 10_000 },
  fullyParallel: true,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: `http://localhost:${WEB_PORT}`,
    trace: "retain-on-failure",
    ...devices["Desktop Chrome"],
    // Locally use the installed Chrome; CI installs Playwright's Chromium.
    channel: process.env.CI ? undefined : "chrome",
  },
  webServer: [
    {
      command:
        `${python} scripts/e2e_db.py && ${python} -m alembic upgrade head && ` +
        `${python} -m uvicorn app.main:app --port ${API_PORT}`,
      cwd: "../backend",
      url: `http://localhost:${API_PORT}/api/v1/health/ready`,
      reuseExistingServer: !process.env.CI,
      timeout: 60_000,
      env: {
        DATABASE_URL: DB,
        REDIS_URL: REDIS,
        LLM_SCRIPTED: "true",
        ENABLE_MOCK_TOOLS: "false",
        CORS_ORIGINS: `["http://localhost:${WEB_PORT}"]`,
        RATE_LIMIT_MESSAGES_PER_MINUTE: "1000",
        RATE_LIMIT_SESSIONS_PER_IP_PER_HOUR: "1000",
        OTEL_EXPORTER_OTLP_ENDPOINT: "",
      },
    },
    {
      command: `npx vite --port ${WEB_PORT} --strictPort`,
      url: `http://localhost:${WEB_PORT}`,
      reuseExistingServer: !process.env.CI,
      env: { VITE_API_PROXY: `http://localhost:${API_PORT}` },
    },
  ],
});
