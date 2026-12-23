import { defineConfig } from "@playwright/test";
export default defineConfig({
  use: {
    baseURL: "http://127.0.0.1:8049",
    channel: "chrome",
    viewport: { width: 1440, height: 900 },
  },
  webServer: {
    command: "REVIEW_HOME=$(mktemp -d) PORT=8049 ../scripts/start",
    url: "http://127.0.0.1:8049/api/projects",
  },
});
