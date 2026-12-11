#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

usage() {
  echo "Usage: $0 {up|down|test|clean}" >&2
  exit 1
}

cmd="${1:-}"
case "$cmd" in
  up)
    docker compose up -d --build
    ;;
  down)
    docker compose down
    ;;
  test)
    ./tests/run-tests.sh
    ;;
  clean)
    docker compose down -v --remove-orphans
    ;;
  *)
    usage
    ;;
esac
