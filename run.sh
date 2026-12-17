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
  trap - EXIT INT TERM
  [[ -n "$UI_PID" ]] && kill "$UI_PID" 2>/dev/null || true
  [[ -n "$API_PID" ]] && kill "$API_PID" 2>/dev/null || true
  [[ -n "$UI_PID" ]] && wait "$UI_PID" 2>/dev/null || true
  [[ -n "$API_PID" ]] && wait "$API_PID" 2>/dev/null || true
}

trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

cd "$ROOT"
echo "Starting KnowledgeHub API at http://127.0.0.1:8001"
"$PYTHON" -m uvicorn knowledge_hub.api.api:app --host 127.0.0.1 --port 8001 &
API_PID=$!

echo "Starting KnowledgeHub frontend; open the Streamlit URL shown below."
"$PYTHON" -m streamlit run scripts/streamlit_app.py &
UI_PID=$!

wait -n "$API_PID" "$UI_PID"
