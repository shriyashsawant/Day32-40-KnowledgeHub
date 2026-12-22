#!/usr/bin/env bash
set -u

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON="$ROOT/.venv/bin/python"
API_PID=""
UI_PID=""

if [[ ! -x "$PYTHON" ]]; then
  echo "Project virtual environment not found. Create it and install dependencies first:"
  echo "  python3 -m venv .venv && .venv/bin/python -m pip install -e ."
  exit 1
fi

cleanup() {
  local exit_status=$?
  trap - EXIT INT TERM
  local pid
  for pid in "$UI_PID" "$API_PID"; do
    if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
      kill -TERM "$pid" 2>/dev/null || true
    fi
  done
  for pid in "$UI_PID" "$API_PID"; do
    if [[ -n "$pid" ]]; then
      wait "$pid" 2>/dev/null || true
    fi
  done
  return "$exit_status"
}

trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

cd "$ROOT"
export PYTHONPATH="$ROOT:$ROOT/backend:$ROOT/backend/src${PYTHONPATH:+:$PYTHONPATH}"
echo "Starting KnowledgeHub API at http://127.0.0.1:8001"
"$PYTHON" -m uvicorn knowledge_hub.api.api:app --host 127.0.0.1 --port 8001 &
API_PID=$!

# FastAPI owns database setup. Wait for its startup to finish before Streamlit reads data.
for _ in {1..50}; do
  if curl --silent --fail http://127.0.0.1:8001/health >/dev/null; then
    break
  fi
  sleep 0.2
done
if ! curl --silent --fail http://127.0.0.1:8001/health >/dev/null; then
  echo "KnowledgeHub API did not become ready. Check its startup error above."
  exit 1
fi

echo "Swagger UI: http://127.0.0.1:8001/docs"
echo "Starting KnowledgeHub frontend; open the Streamlit URL shown below."
"$PYTHON" -m streamlit run frontend/app.py --server.headless true &
UI_PID=$!

# macOS ships Bash 3.2, which does not support `wait -n`.
while kill -0 "$API_PID" 2>/dev/null && kill -0 "$UI_PID" 2>/dev/null; do
  sleep 0.2
done

if ! kill -0 "$API_PID" 2>/dev/null; then
  wait "$API_PID"
  exit_status=$?
else
  wait "$UI_PID"
  exit_status=$?
fi
exit "$exit_status"
