#!/usr/bin/env bash
set -euo pipefail

python3 -m backend.app &
BACKEND_PID=$!
trap 'kill "$BACKEND_PID" 2>/dev/null || true' EXIT

sleep 3
python3 -m detection.detector --demo --cycles 3
python3 scripts/simulate_esp32_node.py --cycles 4

echo "Dashboard live at http://127.0.0.1:5000 (Ctrl+C to stop)"
wait "$BACKEND_PID"
