#!/usr/bin/env bash
# Build lab Docker image, start RITA v5.1.2 ClickHouse backend, and create GNS3 topology.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEMO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
docker pull zeek/zeek:8.0
docker pull ghcr.io/activecm/rita:v5.1.2
docker pull clickhouse/clickhouse-server:24.1.6
TMPD=$(mktemp -d)
cat > "$TMPD/Dockerfile" <<'DFILE'
FROM alpine:latest
RUN apk add --no-cache bash python3 curl openssl iproute2 tcpdump openssh-client sshpass coreutils jq
CMD ["/bin/bash", "-c", "sleep infinity"]
DFILE
docker build -t ag-zeek-lab-host:latest "$TMPD"
rm -rf "$TMPD"
docker compose -f "$DEMO_ROOT/configs/docker-compose.rita.yml" up -d clickhouse
python3 "$SCRIPT_DIR/build_gns3_lab.py"
echo "Lab topology and ClickHouse backend ready! Start nodes in GNS3 and run scripts/run_demo_steps.sh."
