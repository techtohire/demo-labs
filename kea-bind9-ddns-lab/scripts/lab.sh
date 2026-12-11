#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

COMPOSE=(docker compose)
HEALTHY_SERVICES=(kea-lab-bind9 kea-lab-kea kea-lab-kea-ddns)
CLIENT_SERVICES=(kea-lab-client-dynamic kea-lab-client-reserved)
HEALTH_TIMEOUT="${LAB_HEALTH_TIMEOUT:-45}"

usage() {
  cat <<'EOF'
Usage: ./scripts/lab.sh <command>

Commands:
  up      Build and start the lab stack, waiting for core services to become healthy
  down    Stop the lab stack and remove containers, networks, and named volumes
  test    Run the end-to-end automated verification suite (./tests/run-tests.sh)
  clean   Tear down the stack, remove local images, and purge any generated runtime paths
EOF
}

cmd_up() {
  "${COMPOSE[@]}" up -d --build

  echo "Waiting for bind9, kea, and kea-ddns to become healthy..."
  for svc in "${HEALTHY_SERVICES[@]}"; do
    local i=0
    local status="starting"
    while [ "$i" -lt "$HEALTH_TIMEOUT" ]; do
      status="$(docker inspect -f '{{.State.Health.Status}}' "$svc" 2>/dev/null || echo "starting")"
      if [ "$status" = "healthy" ]; then
        echo "  ${svc}: healthy"
        break
      fi
      if [ "$status" = "unhealthy" ]; then
        echo "  ${svc}: unhealthy" >&2
        docker logs "$svc" >&2 || true
        exit 1
      fi
      sleep 1
      i=$((i + 1))
    done

    if [ "$status" != "healthy" ]; then
      echo "Timed out waiting for ${svc} (last status: ${status})" >&2
      docker logs "$svc" >&2 || true
      exit 1
    fi
  done

  for svc in "${CLIENT_SERVICES[@]}"; do
    local state
    state="$(docker inspect -f '{{.State.Status}}' "$svc" 2>/dev/null || echo "missing")"
    if [ "$state" != "running" ]; then
      echo "Client container ${svc} is not running (status: ${state})" >&2
      docker logs "$svc" >&2 || true
      exit 1
    fi
    echo "  ${svc}: running"
  done

  echo "Lab stack is ready."
}

cmd_down() {
  "${COMPOSE[@]}" down -v --remove-orphans
}

cmd_test() {
  exec "${ROOT_DIR}/tests/run-tests.sh" "$@"
}

cmd_clean() {
  "${COMPOSE[@]}" down -v --remove-orphans --rmi local
  rm -rf runtime state generated kea/leases kea/run bind9/var bind9/cache
}

case "${1:-}" in
  up)
    cmd_up
    ;;
  down)
    cmd_down
    ;;
  test)
    shift
    cmd_test "$@"
    ;;
  clean)
    cmd_clean
    ;;
  -h|--help|help)
    usage
    ;;
  *)
    usage >&2
    exit 2
    ;;
esac
