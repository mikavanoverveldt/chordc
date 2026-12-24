// dist/browser/ over HTTP with its _headers applied, the way Cloudflare Pages
// and Netlify do it (matching rules add up), so the real CSP is under test.
import fs from "node:fs";
import http from "node:http";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../../dist/browser", import.meta.url));
const TYPES = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript",
  ".mjs": "text/javascript",
  ".css": "text/css",
  ".json": "application/json",
  ".svg": "image/svg+xml",
  ".wasm": "application/wasm",
};

const rules = [];
for (const line of fs.readFileSync(path.join(root, "_headers"), "utf8").split(/\r?\n/)) {
  if (!line.trim() || line.startsWith("#")) continue;
  if (!/^\s/.test(line)) {
    const source = line.trim().replace(/[.+?^${}()|[\]\\]/g, "\\$&").replace(/\*/g, ".*");
    rules.push({ match: new RegExp(`^${source}$`), headers: [] });
  } else {
    const colon = line.indexOf(":");
    rules.at(-1).headers.push([line.slice(0, colon).trim(), line.slice(colon + 1).trim()]);
  }
}

http
  .createServer((request, response) => {
    const url = new URL(request.url, "http://localhost").pathname;
    const file = path.join(root, url === "/" ? "index.html" : decodeURIComponent(url));
    if (!file.startsWith(root + path.sep) || url === "/_headers" || !fs.existsSync(file)) {
      response.writeHead(404).end();
      return;
    }
    response.setHeader("Content-Type", TYPES[path.extname(file)] ?? "application/octet-stream");
    const headers = new Map();
    for (const rule of rules.filter((rule) => rule.match.test(url))) {
      for (const [name, value] of rule.headers) {
        headers.set(name, headers.has(name) ? `${headers.get(name)}, ${value}` : value);
      }
    }
    for (const [name, value] of headers) response.setHeader(name, value);
    fs.createReadStream(file).pipe(response);
  })
  .listen(Number(process.env.PORT || 8098), "127.0.0.1");
