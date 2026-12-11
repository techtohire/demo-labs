#!/usr/bin/env bash
# install.sh — Install official Ubuntu 24.04 LTS SmokePing packages, bind Apache
# strictly to loopback (127.0.0.1:80), and create isolated local RFC 5737 veth targets.
# Run INSIDE an isolated Ubuntu 24.04 LTS VM (never on a production host).
set -euo pipefail

echo "[1/5] Installing official Ubuntu packages (smokeping, rrdtool, fping, apache2, libapache2-mod-fcgid)..."
echo "postfix postfix/main_mailer_type select Local only" | sudo debconf-set-selections
echo "postfix postfix/mailname string smokeping-lab.local" | sudo debconf-set-selections
sudo DEBIAN_FRONTEND=noninteractive apt-get update -qq
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
  smokeping rrdtool fping apache2 libapache2-mod-fcgid curl

echo "[2/5] Creating isolated local RFC 5737 network namespaces and veth pairs..."
setup_ns() {
  local ns="$1" host_if="$2" ns_if="$3" host_ip="$4" ns_ip="$5" netem="$6"
  sudo ip netns del "$ns" 2>/dev/null || true
  sudo ip link del "$host_if" 2>/dev/null || true
  sudo ip netns add "$ns"
  sudo ip link add "$host_if" type veth peer name "$ns_if"
  sudo ip link set "$ns_if" netns "$ns"
  sudo ip addr add "$host_ip" dev "$host_if"
  sudo ip link set "$host_if" up
  sudo ip netns exec "$ns" ip link set lo up
  sudo ip netns exec "$ns" ip addr add "$ns_ip" dev "$ns_if"
  sudo ip netns exec "$ns" ip link set "$ns_if" up
  if [ -n "$netem" ]; then
    sudo ip netns exec "$ns" tc qdisc add dev "$ns_if" root netem $netem
  fi
}

setup_ns ns_clean  veth-clean0 veth-clean1 192.0.2.254/24    192.0.2.1/24    ""
setup_ns ns_jitter veth-jit0   veth-jit1   198.51.100.254/24 198.51.100.1/24 "delay 22ms 6ms distribution normal"
setup_ns ns_loss   veth-loss0  veth-loss1  203.0.113.254/24  203.0.113.1/24  "delay 45ms 12ms loss 15%"

echo "[3/5] Binding Apache strictly to 127.0.0.1:80 (loopback only)..."
sudo tee /etc/apache2/ports.conf >/dev/null <<'EOF'
# Loopback-only bind for isolated SmokePing lab
Listen 127.0.0.1:80
EOF

sudo tee /etc/apache2/sites-available/000-default.conf >/dev/null <<'EOF'
<VirtualHost 127.0.0.1:80>
    ServerName 127.0.0.1
    ServerAdmin lab-operator@lab.internal
    DocumentRoot /var/www/html
    ErrorLog ${APACHE_LOG_DIR}/error.log
    CustomLog ${APACHE_LOG_DIR}/access.log combined
</VirtualHost>
EOF

sudo tee /etc/apache2/conf-available/smokeping.conf >/dev/null <<'EOF'
ScriptAlias /smokeping/smokeping.cgi /usr/lib/cgi-bin/smokeping.cgi
Alias /smokeping /usr/share/smokeping/www

<Directory "/usr/share/smokeping/www">
    Options FollowSymLinks
    Require local
    DirectoryIndex smokeping.cgi
</Directory>

<Directory "/usr/lib/cgi-bin">
    Require local
</Directory>
EOF

echo "ServerName 127.0.0.1" | sudo tee /etc/apache2/conf-available/servername.conf >/dev/null
sudo a2enconf servername smokeping >/dev/null
sudo a2enmod cgi >/dev/null
sudo apache2ctl configtest
sudo systemctl restart apache2

echo "[4/5] Writing safe loopback and RFC 5737 SmokePing configuration..."
sudo tee /etc/smokeping/config.d/General >/dev/null <<'EOF'
*** General ***

owner    = Network Technician Lab
contact  = lab-operator@lab.internal
mailhost = 127.0.0.1
cgiurl   = http://127.0.0.1/smokeping/smokeping.cgi
syslogfacility = local0

@include /etc/smokeping/config.d/pathnames
EOF

sudo tee /etc/smokeping/config.d/Database >/dev/null <<'EOF'
*** Database ***

step     = 60
pings    = 20

# consfn mrhb steps total

AVERAGE  0.5   1  28800
AVERAGE  0.5  12   9600
    MIN  0.5  12   9600
    MAX  0.5  12   9600
AVERAGE  0.5 144   2400
    MAX  0.5 144   2400
    MIN  0.5 144   2400
EOF

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
sudo cp "${SCRIPT_DIR}/smokeping-targets.sample.conf" /etc/smokeping/config.d/Targets

echo "[5/5] Validating configuration and starting SmokePing..."
sudo systemctl stop smokeping 2>/dev/null || true
sudo rm -rf /var/lib/smokeping/Local /var/lib/smokeping/RFC5737 \
            /var/cache/smokeping/images/Local /var/cache/smokeping/images/RFC5737
sudo install -d -o smokeping -g smokeping /run/smokeping
sudo smokeping --check
sudo systemctl start smokeping

echo "Done. Open http://127.0.0.1/smokeping/smokeping.cgi inside the VM after 2-3 minutes."
