// The browser-only build. `npm run test:e2e:browser` builds it first.
import { defineConfig } from "@playwright/test";
import base from "./playwright.config";

export default defineConfig({
  ...base,
  testDir: "./e2e-browser",
  timeout: 240_000,
  outputDir: "../artifacts/playwright-browser",
  use: { ...base.use, baseURL: "http://127.0.0.1:8098" },
  webServer: {
    command: "node e2e-browser/server.mjs",
    url: "http://127.0.0.1:8098",
    reuseExistingServer: false,
  },
});
