#!/usr/bin/env bash
set -euo pipefail
CI_IP="${CI_IP:-192.168.122.66}"
CLIENT1_IP="${CLIENT1_IP:-10.20.0.10}"
SSH_KEY="${SSH_KEY:-$HOME/.ssh/id_ed25519}"
SSH_OPTS="-i ${SSH_KEY} -o StrictHostKeyChecking=no -o BatchMode=yes"

echo "[deploy] Copying udp_flood.py -> ci -> client1 (${CLIENT1_IP})..."
scp ${SSH_OPTS} "$HOME/fn-lab/attack/udp_flood.py" "netops@${CI_IP}:/tmp/udp_flood.py"
ssh -n ${SSH_OPTS} "netops@${CI_IP}" "scp -i ~/.ssh/id_ed25519 -o StrictHostKeyChecking=no -o BatchMode=yes /tmp/udp_flood.py netops@${CLIENT1_IP}:/home/netops/udp_flood.py && rm -f /tmp/udp_flood.py && ssh -n -i ~/.ssh/id_ed25519 -o StrictHostKeyChecking=no -o BatchMode=yes netops@${CLIENT1_IP} 'chmod +x /home/netops/udp_flood.py && python3 -m py_compile /home/netops/udp_flood.py && ls -l /home/netops/udp_flood.py'"
echo "[deploy] Done."
