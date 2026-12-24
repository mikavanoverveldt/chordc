import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Build straight into the Python package so `pip install` + `chordc serve`
// works with no Node. `base` matches the server's `/static/` mount.
export default defineConfig({
  plugins: [react()],
  base: "/static/",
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
    proxy: {
      "/api": "http://127.0.0.1:8080",
    },
  },
});
