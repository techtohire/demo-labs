#!/usr/bin/env bash
# Smoke test for the Akvorado demo stack (run from the stack directory).
set -euo pipefail
U="${1:-http://127.0.0.1:18081}"
echo "== containers"; docker compose ps --format '{{.Service}}\t{{.Status}}'
echo "== version";   curl -fsS "$U/api/v0/console/version"; echo
echo "== exporters"; curl -fsS "$U/api/v0/console/widget/exporters"; echo
echo "== flow rate"; curl -fsS "$U/api/v0/console/widget/flow-rate"; echo
echo "== kafka topics"
docker compose exec -T kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --list
