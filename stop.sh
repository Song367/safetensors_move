#!/bin/bash

# ==========================================
# 配置区域
# ==========================================
PID_FILE="safetensors_move.pid"
LOG_FILE="safetensors_move.log"
# ==========================================

echo "🛑 Stopping service..."

if [[ -f "$PID_FILE" ]]; then
  PID="$(cat "$PID_FILE" || true)"
  if [[ -n "${PID:-}" ]] && kill -0 "$PID" 2>/dev/null; then
    echo "Killing process $PID..."
    kill "$PID"
    rm -f "$PID_FILE"
    echo "✅ Service stopped."
  else
    echo "⚠️  Process $PID not found or already stopped."
    rm -f "$PID_FILE"
  fi
else
  echo "⚠️  No PID file found ($PID_FILE)."
  echo "If you are sure the service is running, find the PID manually using 'ps aux | grep app:app' and kill it."
fi
