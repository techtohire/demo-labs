#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "Tearing down WireGuard lab containers and networks..."
docker compose down -v --remove-orphans

echo "Removing generated throwaway keys and rendered configs..."
rm -rf generated

echo "Lab torn down cleanly."
