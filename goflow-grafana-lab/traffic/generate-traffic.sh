#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${PROJECT_DIR}"

MODE="${1:-primary}"
TARGET_IP="${TARGET_IP:-10.200.2.10}"

send_tcp_payload() {
    local dst_ip="$1"
    local dst_port="$2"
    local total_bytes="$3"

    docker compose exec -T client1 python3 - "${dst_ip}" "${dst_port}" "${total_bytes}" <<'PY'
import socket
import sys
import time

dst_ip = sys.argv[1]
dst_port = int(sys.argv[2])
total_bytes = int(sys.argv[3])

# Send MSS-sized chunks with TCP_NODELAY and brief pacing so Linux veth TSO/GSO
# does not coalesce writes into >64KB super-packets that wrap IPv4's 16-bit
# total-length field when captured by libpcap/softflowd.
chunk_size = 1400
payload = b"G" * chunk_size
sent = 0
with socket.create_connection((dst_ip, dst_port), timeout=15) as sock:
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    while sent < total_bytes:
        chunk = payload[: min(chunk_size, total_bytes - sent)]
        sock.sendall(chunk)
        sent += len(chunk)
        time.sleep(0.0005)
    sock.shutdown(socket.SHUT_WR)
print(f"Sent {sent} bytes via TCP to {dst_ip}:{dst_port}")
PY
}

run_primary() {
    echo "[traffic] Running primary workload: 10 ICMP pings + 384 KB TCP -> ${TARGET_IP}:8081"
    docker compose exec -T client1 ping -c 10 -i 0.2 -W 2 "${TARGET_IP}"
    send_tcp_payload "${TARGET_IP}" 8081 393216
}

run_freshness() {
    echo "[traffic] Running freshness workload: 320 KB TCP -> ${TARGET_IP}:9091"
    send_tcp_payload "${TARGET_IP}" 9091 327680
}

case "${MODE}" in
    primary)
        run_primary
        ;;
    freshness)
        run_freshness
        ;;
    all)
        run_primary
        run_freshness
        ;;
    *)
        echo "Usage: $0 [primary|freshness|all]" >&2
        exit 2
        ;;
esac
