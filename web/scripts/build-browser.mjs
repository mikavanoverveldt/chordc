// Static site in dist/browser/: the Vite bundle plus py/ (Pyodide, wheels, chordc).
import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { loadPyodide } from "pyodide";
import { build } from "vite";

const web = fileURLToPath(new URL("..", import.meta.url));
const root = path.join(web, "..");
const out = path.join(root, "dist", "browser");
const py = path.join(out, "py");
const pyodide = path.join(web, "node_modules", "pyodide");
const cache = path.join(web, "node_modules", ".cache", "chordc-wheels");
const beta = process.env.VITE_BETA === "1"; // lives beside the real site, on the same origin
const sha256 = (data) => createHash("sha256").update(data).digest("hex");

const lock = JSON.parse(fs.readFileSync(path.join(pyodide, "pyodide-lock.json"), "utf8"));
const { version } = JSON.parse(fs.readFileSync(path.join(pyodide, "package.json"), "utf8"));
const fromPyodide = (name) => {
  const { file_name, sha256 } = lock.packages[name];
  return { url: `https://cdn.jsdelivr.net/pyodide/v${version}/full/${file_name}`, sha256 };
};
const WHEELS = [
  fromPyodide("pyyaml"),
  fromPyodide("pillow"),
  {
    url: "https://files.pythonhosted.org/packages/4a/3c/bf68d44f160b44685fc714f746a954c71d0091b3dc4fd3c8670154b44841/reportlab-5.1.0-py3-none-any.whl",
    sha256: "59fdbaec5efe437095ad1d7292ec9a271c8ca2d3ec75e889c6e61400929b90df",
  },
];

// The page starts Python afresh on every visit, so ship bytecode: compiling the
// sources there took more than half of the start. Only the same Python can make it.
const python = await loadPyodide();
const COMPILE = `
import importlib._bootstrap_external as bootstrap, zipfile
with zipfile.ZipFile("/in.zip") as source, zipfile.ZipFile("/out.zip", "w") as target:
    for info in source.infolist():
        data = source.read(info)
        if info.filename.endswith(".py"):
            code = compile(data, info.filename, "exec", dont_inherit=True)
            data = bootstrap._code_to_hash_pyc(code, bytes(8), False)
            info.filename += "c"
        target.writestr(info, data, zipfile.ZIP_DEFLATED, 9)
`;
function compiled(archive) {
  python.FS.writeFile("/in.zip", archive);
  python.runPython(COMPILE);
  return python.FS.readFile("/out.zip");
}

async function wheel({ url, sha256: expected }) {
  const name = url.split("/").pop();
  const file = path.join(cache, name);
  if (!fs.existsSync(file)) {
    console.log(`fetching ${url}`);
    const response = await fetch(url);
    if (!response.ok) throw new Error(`${url}: HTTP ${response.status}`);
    fs.writeFileSync(file, Buffer.from(await response.arrayBuffer()));
  }
  const data = fs.readFileSync(file);
  if (sha256(data) !== expected) {
    fs.rmSync(file);
    throw new Error(`${name}: sha256 mismatch (removed from the cache)`);
  }
  fs.writeFileSync(path.join(py, name), compiled(data));
  return name;
}

// Sorted entries with fixed dates and modes, so the same sources give the same name.
const ZIP = `
import pathlib, sys, zipfile
root, target = pathlib.Path(sys.argv[1]), sys.argv[2]
files = {p.relative_to(root).as_posix(): p for p in (root / "chordc").rglob("*") if p.is_file()}
with zipfile.ZipFile(target, "w") as archive:
    for name, path in sorted(files.items()):
        if name.startswith("chordc/web/static/") or name == "chordc/desktop.py" or "__pycache__" in name:
            continue
        info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
        info.create_system, info.external_attr = 3, 0o644 << 16
        archive.writestr(info, path.read_bytes(), zipfile.ZIP_DEFLATED, 9)
`;

function zipChordc() {
  const target = path.join(py, "chordc.zip");
  const ran = ["python", "python3"].some(
    (exe) => spawnSync(exe, ["-c", ZIP, root, target], { stdio: "inherit" }).status === 0,
  );
  if (!ran) throw new Error("zipping chordc needs Python on PATH");
  const data = compiled(fs.readFileSync(target));
  fs.rmSync(target);
  const name = `chordc-${sha256(data).slice(0, 16)}.zip`;
  fs.writeFileSync(path.join(py, name), data);
  return name;
}

// CHANGELOG.md in the privacy page's clothes. Knows only the Markdown that file
// uses: headings, one-line bullets, `code`, **bold** and [links](https://...).
function changelog() {
  const inline = (text) =>
    text
      .split(/(`[^`]+`)/)
      .map((part) => {
        const safe = part.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
        if (/^`.+`$/.test(part)) return `<code>${safe.slice(1, -1)}</code>`;
        return safe
          .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
          .replace(/\[([^\]]+)\]\((https:[^)"]+)\)/g, '<a href="$2">$1</a>');
      })
      .join("");
  const body = fs
    .readFileSync(path.join(root, "CHANGELOG.md"), "utf8")
    .split(/\r?\n/)
    .filter((line) => line.trim())
    .map((line) => {
      const [, mark, text] = /^(#{1,3}|-) (.*)$/.exec(line) ?? [null, "", line];
      const tag = mark === "-" ? "li" : mark ? `h${mark.length}` : "p";
      return `<${tag}>${inline(text)}</${tag}>`;
    })
    .join("\n")
    .replace(/(?:<li>.*\n?)+/g, (items) => `<ul>\n${items.trimEnd()}\n</ul>\n`);
  const page = fs.readFileSync(path.join(web, "public-browser", "privacy.html"), "utf8");
  const top = page.slice(0, page.indexOf("<h1>")).replace("<title>Privacy", "<title>Changelog");
  return `${top}${body}</main>\n</body>\n</html>\n`;
}

await build({ root: web, configFile: path.join(web, "vite.browser.config.ts") });
for (const name of ["_headers", "privacy.html", "site-note.js"]) {
  fs.copyFileSync(path.join(web, "public-browser", name), path.join(out, name));
}
fs.writeFileSync(path.join(out, "changelog.html"), changelog());
for (const name of ["LICENSE", "THIRD_PARTY_NOTICES.txt"]) {
  fs.copyFileSync(path.join(root, name), path.join(out, name));
}
fs.mkdirSync(path.join(py, "pyodide"), { recursive: true });
fs.mkdirSync(cache, { recursive: true });
for (const name of ["pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "pyodide-lock.json"]) {
  fs.copyFileSync(path.join(pyodide, name), path.join(py, "pyodide", name));
}
const stdlib = fs.readFileSync(path.join(pyodide, "python_stdlib.zip"));
fs.writeFileSync(path.join(py, "pyodide", "python_stdlib.zip"), compiled(stdlib));
const packages = [];
for (const source of WHEELS) packages.push(await wheel(source));
const manifest = { pyodide: "pyodide/", packages, chordc: zipChordc() };
fs.writeFileSync(path.join(py, "manifest.json"), JSON.stringify(manifest) + "\n");

// Installable from here, not from the folder above as under `chordc serve`.
const app = path.join(out, "manifest.webmanifest");
const named = beta ? { name: "chordc beta", short_name: "chordc beta" } : {};
const installed = { ...JSON.parse(fs.readFileSync(app, "utf8")), ...named, start_url: "./", scope: "./" };
if (beta) {
  const index = path.join(out, "index.html");
  const html = fs.readFileSync(index, "utf8");
  fs.writeFileSync(index, html.replace("<title>chordc editor</title>", "<title>chordc beta</title>"));
}
fs.writeFileSync(app, JSON.stringify(installed, null, 2) + "\n");

// The service worker keeps every file of this build for use offline.
const files = fs
  .readdirSync(out, { recursive: true, withFileTypes: true })
  .filter((entry) => entry.isFile() && !["_headers", "sw.js"].includes(entry.name))
  .map((entry) => path.relative(out, path.join(entry.parentPath, entry.name)).replaceAll("\\", "/"))
  .sort();
const revision = sha256(files.map((name) => name + sha256(fs.readFileSync(path.join(out, name)))).join());
fs.writeFileSync(
  path.join(out, "sw.js"),
  `const PREFIX = "${beta ? "chordc-beta-" : "chordc-site-"}";\nconst VERSION = "${revision.slice(0, 16)}";\nconst FILES = ${JSON.stringify(["./", ...files])};\n` +
    fs.readFileSync(path.join(web, "public-browser", "sw.js"), "utf8"),
);
