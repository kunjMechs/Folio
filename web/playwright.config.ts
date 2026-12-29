import { defineConfig, devices } from "@playwright/test";
export default defineConfig({
  workers: 1,
  use: { baseURL: "http://127.0.0.1:8049" },
  projects: [
    {
      name: "chrome",
      testIgnore: /touch/,
      use: { channel: "chrome", viewport: { width: 1440, height: 900 } },
    },
    ...["iPhone 14", "iPad (gen 7)", "iPad Pro 11 landscape"].map((name) => ({
      name,
      testMatch: /touch/,
      use: devices[name],
    })),
  ],
  webServer: {
    command: "uv run --frozen python folio.py --temporary",
    cwd: "..",
    env: { PORT: "8049", FOLIO_USERS: "admin@gmail.com:Admin@1234" },
    gracefulShutdown: { signal: "SIGINT", timeout: 5000 },
    url: "http://127.0.0.1:8049/",
  },
});
