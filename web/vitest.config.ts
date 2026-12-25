import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";
import app from "./vite.config";

export default defineConfig({
  plugins: [react()],
  define: app.define,
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"],
    restoreMocks: true,
  },
});
