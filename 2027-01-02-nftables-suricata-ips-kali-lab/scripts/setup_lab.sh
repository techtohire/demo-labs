#!/usr/bin/env bash
# Reproducible Lab Setup Script for:
#   2027-01-02-nftables-suricata-ips-kali-lab
#   nftables + Suricata IPS — Filtering Concepts, NFQUEUE Integration, and Kali Scans Blocked Live
#
# Run on Ubuntu-GW (after bringing up the GNS3 topology and Wazuh 4.10.6 Docker stack):
set -euo pipefail

echo "=== 1. Enable IPv4 forwarding on Ubuntu-GW ==="
sudo sysctl -w net.ipv4.ip_forward=1
echo "net.ipv4.ip_forward=1" | sudo tee /etc/sysctl.d/99-gw-forward.conf >/dev/null

echo "=== 2. Install nftables & Suricata 7.0.3 ==="
sudo apt-get update
sudo apt-get install -y nftables suricata jq curl

echo "=== 3. Configure Suricata HOME_NET (DMZ 10.194.20.0/24), AF_PACKET (ens3) & NFQ ==="
sudo cp -n /etc/suricata/suricata.yaml /etc/suricata/suricata.yaml.orig
sudo python3 - <<'PY'
import re
with open("/etc/suricata/suricata.yaml.orig") as f:
    s = f.read()
s = s.replace('HOME_NET: "[192.168.0.0/16,10.0.0.0/8,172.16.0.0/12]"', 'HOME_NET: "[10.194.20.0/24]"')
s = re.sub(r'(af-packet:\n\s+- interface:\s*)eth0', r'\1ens3', s, count=1)
s = s.replace('nfq:\n#  mode: accept', 'nfq:\n  mode: accept\n  fail-open: yes')
with open("/etc/suricata/suricata.yaml", "w") as f:
    f.write(s)
PY

echo "=== 4. Download Full Free Proofpoint ET Open + abuse.ch Rulesets via suricata-update ==="
sudo suricata-update update-sources
sudo suricata-update enable-source et/open
sudo suricata-update enable-source abuse.ch/sslbl-blacklist
sudo suricata-update enable-source abuse.ch/sslbl-ja3
sudo suricata-update enable-source abuse.ch/feodotracker
sudo suricata-update --no-reload

echo "=== 5. Install Phase 1 (IDS), Phase 2 (IPS), and drop.conf ==="
sudo cp configs/nftables-ids.conf /etc/nftables-ids.conf
sudo cp configs/nftables-ips.conf /etc/nftables-ips.conf
sudo cp configs/drop.conf /etc/suricata/drop.conf
sudo nft -c -f /etc/nftables-ids.conf
sudo nft -c -f /etc/nftables-ips.conf

echo "=== 6. Phase 1 IDS Mode ==="
echo "  sudo nft -f /etc/nftables-ids.conf"
echo "  sudo suricata -c /etc/suricata/suricata.yaml -i ens3 -S /var/lib/suricata/rules/suricata.rules -D"

echo "=== 7. Phase 2 Inline NFQUEUE IPS Mode ==="
echo "  sudo suricata-update --no-reload --drop-conf /etc/suricata/drop.conf"
echo "  sudo pkill -9 -x Suricata-Main || true"
echo "  sudo nft -f /etc/nftables-ips.conf"
echo "  sudo suricata -c /etc/suricata/suricata.yaml -q 0 -S /var/lib/suricata/rules/suricata.rules -D"
