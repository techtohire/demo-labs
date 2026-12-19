#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
HOST="${DASHBOARD_HOST:-127.0.0.1}"
PORT="${DASHBOARD_PORT:-8085}"
DB_PATH="${PMACCT_DB_PATH:-${PROJECT_DIR}/data/bgp_flows.db}"
PID_FILE="/tmp/pmacct-dashboard.pid"
LOG_FILE="/tmp/pmacct-dashboard.log"

is_running() {
  if [[ -f "${PID_FILE}" ]]; then
    local pid
    pid="$(cat "${PID_FILE}" 2>/dev/null || true)"
    if [[ -n "${pid}" ]] && kill -0 "${pid}" 2>/dev/null; then
      return 0
    fi
  fi
  return 1
}

stop_server() {
  if is_running; then
    local pid
    pid="$(cat "${PID_FILE}")"
    kill "${pid}" 2>/dev/null || true
    for _ in {1..15}; do
      if ! kill -0 "${pid}" 2>/dev/null; then
        break
      fi
      sleep 0.2
    done
    rm -f "${PID_FILE}"
  fi
  # Clean up any stray dashboard.py listening on the same port
  pkill -f "web/dashboard.py.*--port ${PORT}" 2>/dev/null || true
}

start_server() {
  if is_running; then
    echo "Dashboard already running (PID $(cat "${PID_FILE}")) on http://${HOST}:${PORT}"
    return 0
  fi
  stop_server
  nohup python3 "${SCRIPT_DIR}/dashboard.py" \
    --host "${HOST}" \
    --port "${PORT}" \
    --db "${DB_PATH}" \
    --project-dir "${PROJECT_DIR}" \
    >> "${LOG_FILE}" 2>&1 < /dev/null &
  echo $! > "${PID_FILE}"

  for _ in {1..25}; do
    if curl -fsS "http://${HOST}:${PORT}/api/health" >/dev/null 2>&1; then
      echo "Dashboard started (PID $(cat "${PID_FILE}")) on http://${HOST}:${PORT}"
      return 0
    fi
    sleep 0.2
  done

  echo "ERROR: Dashboard failed to become healthy on http://${HOST}:${PORT}" >&2
  tail -n 20 "${LOG_FILE}" >&2 || true
  exit 1
}

case "${1:-start}" in
  start)
    start_server
    ;;
  stop)
    stop_server
    echo "Dashboard stopped."
    ;;
  restart)
    stop_server
    start_server
    ;;
  status)
    if is_running && curl -fsS "http://${HOST}:${PORT}/api/health" >/dev/null 2>&1; then
      echo "Dashboard running (PID $(cat "${PID_FILE}")) on http://${HOST}:${PORT}"
      curl -fsS "http://${HOST}:${PORT}/api/health"
      echo
    else
      echo "Dashboard is not running."
      exit 1
    fi
    ;;
  *)
    echo "Usage: $0 {start|stop|restart|status}" >&2
    exit 1
    ;;
esac
