#!/bin/zsh
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
HOST="${PDDB_HOST:-127.0.0.1}"
PORT="${PDDB_PORT:-8000}"
URL="${PDDB_URL:-http://${HOST}:${PORT}}"
OPEN_BROWSER="${PDDB_OPEN_BROWSER:-1}"

cd "$ROOT_DIR"

open_url() {
  if [[ "$OPEN_BROWSER" != "0" ]] && command -v open >/dev/null 2>&1; then
    open "$URL" >/dev/null 2>&1 || true
  fi
}

health_check() {
  local python_bin=""
  if [[ -x ".venv/bin/python" ]]; then
    python_bin=".venv/bin/python"
  elif command -v python3 >/dev/null 2>&1; then
    python_bin="$(command -v python3)"
  fi

  if [[ -n "$python_bin" ]]; then
    "$python_bin" -c 'import sys, urllib.request
try:
    response = urllib.request.urlopen(sys.argv[1], timeout=2)
    sys.exit(0 if response.status == 200 else 1)
except Exception:
    sys.exit(1)
' "${URL}/health" >/dev/null 2>&1
    return $?
  fi

  command -v curl >/dev/null 2>&1 && curl -fsS "${URL}/health" >/dev/null 2>&1
}

if health_check; then
  echo "PDDB Compliance is already running at ${URL}"
  open_url
  exit 0
fi

if command -v lsof >/dev/null 2>&1 && lsof -ti "tcp:${PORT}" >/dev/null 2>&1; then
  echo "Port ${PORT} is already in use. Opening ${URL}."
  echo "If the page does not load, stop the process using port ${PORT} and run this again."
  open_url
  exit 0
fi

if [[ ! -x ".venv/bin/python" ]]; then
  echo "Creating local Python environment..."
  python3 -m venv .venv
fi

if [[ ! -x ".venv/bin/uvicorn" ]]; then
  echo "Installing project dependencies..."
  .venv/bin/python -m pip install -e ".[test]"
fi

echo "Starting PDDB Compliance at ${URL}"
.venv/bin/python -m uvicorn app.main:app --host "$HOST" --port "$PORT" &
SERVER_PID=$!

cleanup() {
  if kill -0 "$SERVER_PID" >/dev/null 2>&1; then
    kill "$SERVER_PID" >/dev/null 2>&1 || true
  fi
}
trap cleanup INT TERM

for _ in {1..60}; do
  if health_check; then
    echo "App is ready: ${URL}"
    open_url
    wait "$SERVER_PID"
    exit $?
  fi
  if ! kill -0 "$SERVER_PID" >/dev/null 2>&1; then
    wait "$SERVER_PID"
    exit $?
  fi
  sleep 1
done

echo "Server did not become ready within 60 seconds."
cleanup
exit 1
