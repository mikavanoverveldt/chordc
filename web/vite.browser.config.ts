import { fileURLToPath } from "node:url";
import { defineConfig, mergeConfig, type Plugin } from "vite";
import base from "./vite.config";

// The static, server-less site in dist/browser/ (see scripts/build-browser.mjs).
const asIndex: Plugin = {
  name: "browser-html-as-index",
  enforce: "post",
  generateBundle(_, bundle) {
    bundle["browser.html"].fileName = "index.html";
  },
};

export default mergeConfig(
  base,
  defineConfig({
    base: "./",
    plugins: [asIndex],
    worker: { format: "es" },
    build: {
      outDir: fileURLToPath(new URL("../dist/browser", import.meta.url)),
      rollupOptions: { input: fileURLToPath(new URL("./browser.html", import.meta.url)) },
    },
  }),
);
