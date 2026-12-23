import { defineConfig } from "@playwright/test";
export default defineConfig({
  use: {
    baseURL: "http://127.0.0.1:8049",
    channel: "chrome",
    viewport: { width: 1440, height: 900 },
  },
  webServer: {
    command: "PORT=8049 ../scripts/start --temporary",
    gracefulShutdown: { signal: "SIGINT", timeout: 5000 },
    url: "http://127.0.0.1:8049/api/projects",
  },
});
