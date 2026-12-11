#!/usr/bin/env bash
# Start the STEVIA console (Linux/macOS). Usage: ./run_console.sh [port]
cd "$(dirname "$0")"
source .venv/bin/activate
exec uvicorn console.server:app --host 127.0.0.1 --port "${1:-8800}"
