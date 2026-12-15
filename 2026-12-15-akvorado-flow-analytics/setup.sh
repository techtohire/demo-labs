#!/usr/bin/env bash
# Fetch the official Akvorado quickstart and apply our lab settings.
# Usage: ./setup.sh [target-dir]   (default: ./akvorado)
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
DST="${1:-akvorado}"
mkdir -p "$DST" && cd "$DST"
curl -sL https://github.com/akvorado/akvorado/releases/latest/download/docker-compose-quickstart.tar.gz | tar zxf -
cp "$HERE/docker-compose-local.yml" docker/docker-compose-local.yml
sed -i 's/^COMPOSE_PROJECT_NAME=.*/COMPOSE_PROJECT_NAME=akvorado-lab/' .env
# enable the built-in demo exporters (synthetic flows, documentation prefixes)
sed -i 's/^# COMPOSE_PROFILES=\(.*\)demo$/COMPOSE_PROFILES=\1demo/' .env
grep -E '^(COMPOSE_PROJECT_NAME|COMPOSE_PROFILES)' .env
echo "Now run: cd $DST && docker compose up --wait   then open http://127.0.0.1:18081"
