#!/usr/bin/env bash
set -e
echo "Waiting for both Ubuntu Desktop agents to reach Active state on wazuh.manager..."
for i in $(seq 1 20); do
  active=$(docker exec single-node-wazuh.manager-1 /var/ossec/bin/agent_control -l | grep -c "Active" || true)
  if [ "$active" -ge 3 ]; then
    break
  fi
  sleep 2
done
docker exec single-node-wazuh.manager-1 /var/ossec/bin/agent_control -l
