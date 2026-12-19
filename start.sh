#!/usr/bin/env bash
# Bootstrap a local checkout, then supervise both development servers.
set -euo pipefail
root="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
cd "$root"

fail() { printf '%s\n' "$*" >&2; exit 1; }
command -v npm >/dev/null && node -e 'process.exit(Number(process.versions.node.split(".")[0]) < 20 ? 1 : 0)' ||
  fail "Install Node.js 20 or newer with npm, then rerun ./start.sh."

python_bin="backend/venv/bin/python"
if [[ ! -x "$python_bin" ]]; then
  interpreter="${PYTHON:-}"
  if [[ -z "$interpreter" ]]; then
    for candidate in python3.12 python3.11 python3; do
      if command -v "$candidate" >/dev/null; then
        interpreter="$candidate"
        break
      fi
    done
  fi
  [[ -n "$interpreter" ]] || fail "Install Python 3.12 with venv support."
  "$interpreter" -c 'import sys; sys.exit(sys.version_info < (3, 11))' ||
    fail "Python 3.11 or newer is required. Python 3.12 is recommended."
  echo "Creating the backend virtual environment..."
  "$interpreter" -m venv backend/venv
fi

# Skip package downloads on subsequent runs. Retry an incomplete first install.
if ! "$python_bin" - <<'PY'
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

for line in Path("backend/requirements.txt").read_text().splitlines():
    pin = line.partition("#")[0].strip()
    if not pin:
        continue
    name, _, expected = pin.partition("==")
    try:
        if version(name.partition("[")[0]) != expected:
            raise SystemExit(1)
    except PackageNotFoundError:
        raise SystemExit(1)
PY
then
  echo "Installing Python dependencies..."
  "$python_bin" -m pip install --disable-pip-version-check -r backend/requirements.txt
fi

if [[ ! -x frontend/node_modules/.bin/vite ||
      frontend/package-lock.json -nt frontend/node_modules/.package-lock.json ]]; then
  echo "Installing frontend dependencies..."
  (cd frontend && npm ci --no-audit --no-fund)
fi

if [[ ! -f backend/.env ]]; then
  (umask 077 && cp -n .env.example backend/.env)
  echo "Created backend/.env from the example."
fi

# Only change the launcher process. Never write a key or override an existing .env.
mode=$(cd backend && venv/bin/python -c 'from app.config import get_settings; s = get_settings(); print("local" if s.llm_provider == "local" or not s.openai_api_key.strip() else "openai")')
if [[ "$mode" == local ]]; then
  export LLM_PROVIDER=local
  export LANGSMITH_METRICS_ENABLED=false
  echo "Local demo: search and cited excerpts, no model calls."
else
  echo "OpenAI mode: submitting questions may incur API charges."
fi

backend_pid=""
frontend_pid=""
cleanup() {
  trap - INT TERM EXIT
  for pid in "$backend_pid" "$frontend_pid"; do
    if [[ -n "$pid" ]]; then
      kill "$pid" 2>/dev/null || true
      wait "$pid" 2>/dev/null || true
    fi
  done
}
trap cleanup EXIT
trap 'exit 0' INT TERM

(
  cd backend
  exec venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 \
    --reload --reload-dir "$root/backend" \
    --reload-include '*.skill.md' --reload-include '.env' \
    --reload-exclude 'venv' --reload-exclude '.venv'
) &
backend_pid=$!
(
  cd frontend
  exec node_modules/.bin/vite --host localhost --strictPort
) &
frontend_pid=$!

echo "Open http://localhost:5173 once both servers are ready. Press Ctrl+C to stop."
while kill -0 "$backend_pid" 2>/dev/null && kill -0 "$frontend_pid" 2>/dev/null; do
  sleep 1
done
fail "A server stopped. Check the messages above and ports 8000 and 5173."
