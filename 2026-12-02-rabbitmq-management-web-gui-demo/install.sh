#!/usr/bin/env bash
# Install official Community RabbitMQ on Ubuntu 24.04 LTS (Noble),
# enable rabbitmq_management, and bind AMQP + Management HTTP listeners
# strictly to loopback (127.0.0.1).
#
# Official sources:
# - https://www.rabbitmq.com/docs/install-debian
# - https://www.rabbitmq.com/docs/management
# - https://www.rabbitmq.com/docs/networking
# - https://www.rabbitmq.com/docs/access-control

set -euo pipefail

RABBITMQ_AMQP_IP="${RABBITMQ_AMQP_IP:-127.0.0.1}"
RABBITMQ_AMQP_PORT="${RABBITMQ_AMQP_PORT:-5672}"
RABBITMQ_MGMT_IP="${RABBITMQ_MGMT_IP:-127.0.0.1}"
RABBITMQ_MGMT_PORT="${RABBITMQ_MGMT_PORT:-15672}"

echo "[1/5] Installing prerequisite packages..."
sudo apt-get update -y
sudo apt-get install -y curl gnupg apt-transport-https

echo "[2/5] Adding Team RabbitMQ signing key and official apt repositories (Ubuntu 24.04 Noble)..."
curl -1sLf "https://keys.openpgp.org/vks/v1/by-fingerprint/0A9AF2115F4687BD29803A206B73A36E6026DFCA" \
  | sudo gpg --dearmor --yes \
  | sudo tee /usr/share/keyrings/com.rabbitmq.team.gpg > /dev/null

sudo tee /etc/apt/sources.list.d/rabbitmq.list > /dev/null <<'EOF'
## Modern Erlang/OTP releases (Team RabbitMQ)
deb [arch=amd64 signed-by=/usr/share/keyrings/com.rabbitmq.team.gpg] https://deb1.rabbitmq.com/rabbitmq-erlang/ubuntu/noble noble main
deb [arch=amd64 signed-by=/usr/share/keyrings/com.rabbitmq.team.gpg] https://deb2.rabbitmq.com/rabbitmq-erlang/ubuntu/noble noble main
## Latest RabbitMQ releases (Team RabbitMQ)
deb [arch=amd64 signed-by=/usr/share/keyrings/com.rabbitmq.team.gpg] https://deb1.rabbitmq.com/rabbitmq-server/ubuntu/noble noble main
deb [arch=amd64 signed-by=/usr/share/keyrings/com.rabbitmq.team.gpg] https://deb2.rabbitmq.com/rabbitmq-server/ubuntu/noble noble main
EOF

sudo apt-get update -y

echo "[3/5] Installing Erlang/OTP and rabbitmq-server from Team RabbitMQ repositories..."
sudo apt-get install -y \
  erlang-base \
  erlang-asn1 erlang-crypto erlang-eldap erlang-ftp erlang-inets \
  erlang-mnesia erlang-os-mon erlang-parsetools erlang-public-key \
  erlang-runtime-tools erlang-snmp erlang-ssl \
  erlang-syntax-tools erlang-tftp erlang-tools erlang-xmerl

sudo apt-get install -y rabbitmq-server --fix-missing

echo "[4/5] Writing loopback-only /etc/rabbitmq/rabbitmq.conf..."
sudo tee /etc/rabbitmq/rabbitmq.conf > /dev/null <<EOF
# Isolated lab configuration: loopback-only listeners
# Ref: https://www.rabbitmq.com/docs/networking
# Ref: https://www.rabbitmq.com/docs/management
listeners.tcp.default = ${RABBITMQ_AMQP_IP}:${RABBITMQ_AMQP_PORT}
management.tcp.ip = ${RABBITMQ_MGMT_IP}
management.tcp.port = ${RABBITMQ_MGMT_PORT}
EOF

echo "[5/5] Restarting rabbitmq-server to apply loopback config and enabling rabbitmq_management..."
sudo systemctl enable rabbitmq-server
sudo systemctl restart rabbitmq-server

# Per official Management Plugin docs, a node restart is not required after plugin activation.
sudo rabbitmq-plugins enable rabbitmq_management

echo "Done. Run ./verify.sh to confirm loopback listeners and plugin status."
