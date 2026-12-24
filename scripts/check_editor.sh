#!/usr/bin/env bash
# Front-end gate: typecheck, lint, unit tests, production build, then the
# Playwright journeys against a real `chordc serve` process.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WEB="$ROOT/web"
PORT="${CHORDC_E2E_PORT:-8099}"
FOLDER="$(mktemp -d "${TMPDIR:-/tmp}/chordc-editor-e2e.XXXXXX")"
LOG="$FOLDER/server.log"
SERVER_PID=""

cleanup() {
  if [[ -n "$SERVER_PID" ]]; then
    kill "$SERVER_PID" 2>/dev/null || true
    wait "$SERVER_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT

cd "$WEB"
if [[ ! -d node_modules ]]; then
  npm ci
fi

npm run typecheck
npm run lint
npm test
npm run build

cat >"$FOLDER/seed.txt" <<'CHART'
---
title: Seed Chart
artist: Editor Tests
key: C
---

: Verse
C G Am F
C G F G
CHART

cd "$ROOT"
python -m chordc serve --folder "$FOLDER" --host 127.0.0.1 \
  --port "$PORT" --no-browser >"$LOG" 2>&1 &
SERVER_PID=$!

for _ in $(seq 1 80); do
  if curl -fsS "http://127.0.0.1:$PORT/api/health" >/dev/null 2>&1; then
    break
  fi
  if ! kill -0 "$SERVER_PID" 2>/dev/null; then
    cat "$LOG" >&2
    echo "editor server exited during start-up" >&2
    exit 1
  fi
  sleep 0.1
done

if ! curl -fsS "http://127.0.0.1:$PORT/api/health" >/dev/null 2>&1; then
  cat "$LOG" >&2
  echo "editor server did not become healthy on port $PORT" >&2
  exit 1
fi

cd "$WEB"
CHORDC_E2E_BASE="http://127.0.0.1:$PORT" npm run test:e2e
