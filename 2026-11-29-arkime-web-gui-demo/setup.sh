#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

echo "[1/6] Checking Docker daemon..."
for i in $(seq 1 40); do
  st=$(systemctl is-active docker 2>/dev/null || true)
  if [ "$st" = "active" ]; then
    echo "Docker is active."
    break
  fi
  echo "Waiting for docker.service ($st, attempt $i)..."
  sleep 3
done

echo "[2/6] Setting vm.max_map_count for OpenSearch..."
sudo -n sysctl -w vm.max_map_count=262144 2>/dev/null || sysctl -w vm.max_map_count=262144 2>/dev/null || true

echo "[3/6] Ensuring OpenSearch is healthy..."
docker compose up -d arkime-demo-opensearch
for i in $(seq 1 40); do
  if docker exec arkime-demo-opensearch curl -fsS http://127.0.0.1:9200/_cluster/health >/dev/null 2>&1; then
    echo "OpenSearch is healthy."
    break
  fi
  sleep 3
done

echo "[4/6] Stopping Viewer before clean DB init and PCAP ingest..."
docker compose stop arkime-demo-viewer || true
rm -f pcap/arkime-demo-*.pcap*

echo "[5/6] Initializing Arkime database schema and lab admin user..."
docker compose run --rm arkime-demo-tools \
  "echo INIT | /opt/arkime/db/db.pl http://arkime-demo-opensearch:9200 init"

docker compose run --rm arkime-demo-tools \
  "/opt/arkime/bin/arkime_add_user.sh -c /opt/arkime/etc/config.ini admin 'Lab Admin' arkime-lab-demo --admin"

echo "[6/6] Ingesting RFC 5737 synthetic lab PCAP with full protocol parsers..."
docker compose run --rm arkime-demo-tools \
  "cd /opt/arkime && /opt/arkime/bin/capture -c /opt/arkime/etc/config.ini -n arkime-demo -r /opt/arkime/raw/lab-sample.pcap --copy"

echo "Starting Arkime Viewer Web GUI on http://127.0.0.1:8005 ..."
docker compose up -d arkime-demo-viewer

for i in $(seq 1 30); do
  code=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8005 || true)
  if [ "$code" = "200" ] || [ "$code" = "401" ]; then
    echo "Arkime Viewer is responding on http://127.0.0.1:8005 (HTTP $code)"
    break
  fi
  sleep 2
done

echo "Verifying indexed sessions via Viewer API..."
curl -s --digest -u admin:arkime-lab-demo 'http://127.0.0.1:8005/api/sessions?date=-1&length=25' | python3 -c "
import json, sys
d = json.load(sys.stdin)
print('recordsTotal:', d.get('recordsTotal'), 'recordsFiltered:', d.get('recordsFiltered'))
for row in d.get('data', []):
    print(' ', row.get('protocol'), row.get('source',{}).get('ip'), row.get('source',{}).get('port'), '->', row.get('destination',{}).get('ip'), row.get('destination',{}).get('port'), 'pkts:', row.get('network',{}).get('packets'))
"
docker compose ps
