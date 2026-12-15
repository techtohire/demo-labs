#!/usr/bin/env bash
# Start DVWA bound to the Docker bridge address only (not exposed on the LAN).
set -euo pipefail
docker rm -f dvwa 2>/dev/null || true
docker run -d --name dvwa --restart unless-stopped -p 172.17.0.1:8081:80 vulnerables/web-dvwa
echo "DVWA: http://172.17.0.1:8081  (run setup.php once, then set DVWA Security = Low)"
