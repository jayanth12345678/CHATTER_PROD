import { defineConfig, devices } from "@playwright/test";
import path from "node:path";

// `npm run test:e2e` is always run from `frontend/`, which keeps these paths
// predictable on Windows and Linux.
const frontendDir = process.cwd();
const repoRoot = path.resolve(frontendDir, "..");
// Local development keeps the repo venv; CI and other environments can point
// CHATTER_PYTHON at the interpreter that already has the backend deps.
const python =
  process.env.CHATTER_PYTHON ??
  path.join(
    repoRoot,
    "venv",
    process.platform === "win32" ? "Scripts/python.exe" : "bin/python",
  );

const apiPort = Number(process.env.E2E_API_PORT ?? 8015);
const webPort = Number(process.env.E2E_WEB_PORT ?? 5174);
const apiUrl = `http://127.0.0.1:${apiPort}`;
const webUrl = `http://127.0.0.1:${webPort}`;

export default defineConfig({
  testDir: "./e2e",
  timeout: 90_000,
  expect: { timeout: 20_000 },
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : [["list"]],
  use: {
    baseURL: webUrl,
    trace: "retain-on-failure",
    video: "retain-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    {
      command: `"${python}" -m scripts.e2e_server`,
      cwd: path.join(repoRoot, "backend"),
      url: `${apiUrl}/health/ready`,
      reuseExistingServer: false,
      timeout: 180_000,
      env: {
        ...process.env,
        E2E_API_PORT: String(apiPort),
        E2E_WEB_PORT: String(webPort),
      },
    },
    {
      command: `npm run dev -- --port ${webPort} --strictPort --bypass-lock`,
      cwd: frontendDir,
      url: webUrl,
      reuseExistingServer: false,
      timeout: 120_000,
      env: {
        ...process.env,
        CHATTER_API_PROXY: apiUrl,
      },
    },
  ],
});
