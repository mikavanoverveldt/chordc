import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The one place the version is typed is the Python package.
const init = readFileSync(new URL("../chordc/__init__.py", import.meta.url), "utf8");
const version = /^__version__ = "(.+)"/m.exec(init)![1];

// Build straight into the Python package so `pip install` + `chordc serve`
// works with no Node. `base` matches the server's `/static/` mount.
export default defineConfig({
  plugins: [react()],
  base: "/static/",
  define: { __APP_VERSION__: JSON.stringify(version) },
  build: {
    outDir: fileURLToPath(new URL("../chordc/web/static", import.meta.url)),
    emptyOutDir: true,
    sourcemap: false,
    target: "es2022",
    rollupOptions: {
      output: {
        // Keep the editor responsive: React, CodeMirror and pdf.js load as
        // separate cacheable chunks instead of one ~1 MB bundle.
        manualChunks: {
          react: ["react", "react-dom"],
          codemirror: [
            "@codemirror/autocomplete",
            "@codemirror/commands",
            "@codemirror/language",
            "@codemirror/search",
            "@codemirror/state",
            "@codemirror/view",
          ],
          pdfjs: ["pdfjs-dist"],
        },
      },
    },
  },
  server: {
    port: 5173,
    // The demo sheets live beside web/, outside what the dev server reads by default.
    fs: { allow: [".", "../examples/demo"].map((path) => fileURLToPath(new URL(path, import.meta.url))) },
    proxy: {
      "/api": "http://127.0.0.1:8080",
    },
  },
});
