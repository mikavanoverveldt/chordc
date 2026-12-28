# AGENTS.md

chordc: plain-text chord charts to PDF, plus a local web editor.

## Repo map

- `chordc/parser.py` — input syntax to `Document` (see `SPEC.md`).
- `chordc/layout.py` — document to positioned primitives; `check_layout` invariants.
- `chordc/render_pdf.py`, `chordc/render_html.py` — draw a layout.
- `chordc/compile.py` — parse + layout + render pipeline; `RenderOptions`.
- `chordc/api.py` — JSON facade used by the editor.
- `chordc/cli.py` — `chordc` command.
- `chordc/web/app.py` — editor HTTP server; `chordc/web/service.py` — folder/file service.
- `web/` — Vite/React/CodeMirror/pdf.js editor source. `npm run build` writes
  the committed bundle to `chordc/web/static/` (never edit it by hand).
- `tests/` — Python tests; `web/src/**/*.test.*` — front-end unit tests;
  `web/e2e/` — three Playwright journeys.
- `examples/` — input charts only; PDFs are generated, never committed.

## Run

- One Python test: `python -m pytest tests/test_parser.py -q -x`
- Full Python suite: `python -m pytest -q`
- Front-end: `cd web && npm run typecheck && npm test`
- Editor end-to-end: `cd web && npx playwright test`
- Rebuild examples on demand: `python scripts/rebuild_examples.py`

## Rules

- Keep the project small. Delete first; do not add abstractions, layers,
  registries, snapshots, progress/status files or extra documentation.
- One task at a time. Read only the files the task needs.
- Run only the tests a change can affect: a change in `web/` alone needs no
  Python suite, a change in `chordc/` alone no front-end tests, a text change
  none. Run everything only for changes across both, or before a release. Do
  not repeat a run that passed if nothing it covers has changed.
- Do not commit generated files (`chordc-editor.json`, `artifacts/`,
  `node_modules`, example PDFs, test output).
- Update `README.md` or `SPEC.md` only when behaviour changes; no other docs.
- Commit messages: `simplify <n>: <what was removed>` or
  `<tier>.<n>: <short name>`.
