#!/usr/bin/env bash
# Deploy c2srv (dnsmasq + nginx + static content) and wkstn1/wkstn2 traffic services
# from `sensor` (10.20.0.50) over SSH key auth, then verify DNS & all 3 HTTP vhosts.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SSH_OPTS=(-o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o BatchMode=yes -o LogLevel=ERROR -o ConnectTimeout=10)
USER_NAME="netops"

C2SRV_IP="198.51.100.20"
WKSTN1_IP="10.20.0.10"
WKSTN2_IP="10.20.0.20"

echo "=== [1/4] Deploying dnsmasq + nginx on c2srv (${C2SRV_IP}) ==="
scp "${SSH_OPTS[@]}" \
  "${SCRIPT_DIR}/c2srv/dnsmasq-lab.conf" \
  "${SCRIPT_DIR}/c2srv/nginx-lab.conf" \
  "${SCRIPT_DIR}/c2srv/generate_site_content.py" \
  "${USER_NAME}@${C2SRV_IP}:/tmp/"

ssh "${SSH_OPTS[@]}" "${USER_NAME}@${C2SRV_IP}" 'bash -s' <<'REMOTE_C2'
set -euo pipefail

# Generate static site content
sudo python3 /tmp/generate_site_content.py
sudo chown -R www-data:www-data /var/www/portal /var/www/updates

# Configure dnsmasq bound strictly to 198.51.100.20:53 (coexists with systemd-resolved on 127.0.0.53)
sudo mkdir -p /etc/dnsmasq.d
sudo rm -f /etc/dnsmasq.d/lab-dns.conf
sudo install -m 644 /tmp/dnsmasq-lab.conf /etc/dnsmasq.d/lab-dns.conf
sudo touch /var/log/dnsmasq-lab.log
sudo chown dnsmasq:nogroup /var/log/dnsmasq-lab.log || sudo chmod 666 /var/log/dnsmasq-lab.log
sudo dnsmasq --test
sudo systemctl enable dnsmasq >/dev/null 2>&1 || true
sudo systemctl restart dnsmasq
sudo systemctl is-active dnsmasq

# Configure nginx with 3 RFC 5737 HTTP vhosts
sudo rm -f /etc/nginx/sites-enabled/default
sudo install -m 644 /tmp/nginx-lab.conf /etc/nginx/sites-available/lab-vhosts.conf
sudo ln -sfn /etc/nginx/sites-available/lab-vhosts.conf /etc/nginx/sites-enabled/lab-vhosts.conf
sudo nginx -t
sudo systemctl enable nginx >/dev/null 2>&1 || true
sudo systemctl restart nginx
sudo systemctl is-active nginx

rm -f /tmp/dnsmasq-lab.conf /tmp/nginx-lab.conf /tmp/generate_site_content.py
sudo ss -lntup | grep -E '198\.51\.100\.(10|20|30):(53|80|8080)' || true
REMOTE_C2

echo "=== [2/4] Deploying lab-beacon + lab-normal on wkstn1 (${WKSTN1_IP}) ==="
scp "${SSH_OPTS[@]}" \
  "${SCRIPT_DIR}/beacon.py" \
  "${SCRIPT_DIR}/normal_browse.py" \
  "${SCRIPT_DIR}/systemd/lab-beacon.service" \
  "${SCRIPT_DIR}/systemd/lab-normal.service" \
  "${USER_NAME}@${WKSTN1_IP}:/tmp/"

ssh "${SSH_OPTS[@]}" "${USER_NAME}@${WKSTN1_IP}" 'bash -s' <<'REMOTE_W1'
set -euo pipefail
sudo mkdir -p /opt/lab-traffic
sudo install -m 755 /tmp/beacon.py /opt/lab-traffic/beacon.py
sudo install -m 755 /tmp/normal_browse.py /opt/lab-traffic/normal_browse.py
sudo install -m 644 /tmp/lab-beacon.service /etc/systemd/system/lab-beacon.service
sudo install -m 644 /tmp/lab-normal.service /etc/systemd/system/lab-normal.service
rm -f /tmp/beacon.py /tmp/normal_browse.py /tmp/lab-beacon.service /tmp/lab-normal.service

sudo systemctl daemon-reload
sudo systemctl enable --now lab-beacon.service lab-normal.service
sudo systemctl restart lab-beacon.service lab-normal.service
sudo systemctl is-active lab-beacon.service lab-normal.service
REMOTE_W1

echo "=== [3/4] Deploying lab-benign-periodic + lab-normal on wkstn2 (${WKSTN2_IP}) ==="
scp "${SSH_OPTS[@]}" \
  "${SCRIPT_DIR}/benign_periodic.py" \
  "${SCRIPT_DIR}/normal_browse.py" \
  "${SCRIPT_DIR}/systemd/lab-benign-periodic.service" \
  "${SCRIPT_DIR}/systemd/lab-normal.service" \
  "${USER_NAME}@${WKSTN2_IP}:/tmp/"

ssh "${SSH_OPTS[@]}" "${USER_NAME}@${WKSTN2_IP}" 'bash -s' <<'REMOTE_W2'
set -euo pipefail
sudo mkdir -p /opt/lab-traffic
sudo install -m 755 /tmp/benign_periodic.py /opt/lab-traffic/benign_periodic.py
sudo install -m 755 /tmp/normal_browse.py /opt/lab-traffic/normal_browse.py
sudo install -m 644 /tmp/lab-benign-periodic.service /etc/systemd/system/lab-benign-periodic.service
sudo install -m 644 /tmp/lab-normal.service /etc/systemd/system/lab-normal.service
rm -f /tmp/benign_periodic.py /tmp/normal_browse.py /tmp/lab-benign-periodic.service /tmp/lab-normal.service

sudo systemctl daemon-reload
sudo systemctl enable --now lab-benign-periodic.service lab-normal.service
sudo systemctl restart lab-benign-periodic.service lab-normal.service
sudo systemctl is-active lab-benign-periodic.service lab-normal.service
REMOTE_W2

TRAFFIC_START_UTC="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo "=== [4/4] Verifying DNS and all 3 HTTP vhosts from wkstn1 and wkstn2 ==="

for HOST_IP in "${WKSTN1_IP}" "${WKSTN2_IP}"; do
  echo "--- Verifying from ${HOST_IP} ---"
  ssh "${SSH_OPTS[@]}" "${USER_NAME}@${HOST_IP}" 'bash -s' <<'REMOTE_CHK'
set -euo pipefail
for FQDN in cdn-sync.telemetry-lab.example portal.corp-lab.example updates.corp-lab.example; do
  RES="$(getent ahostsv4 "${FQDN}" | awk '{print $1; exit}')"
  echo "  DNS ${FQDN} -> ${RES}"
  test -n "${RES}"
done

C1="$(curl -sS -m 5 -w ' [HTTP %{http_code}]' -A 'SyncAgent/0.1' 'http://cdn-sync.telemetry-lab.example:8080/api/v1/checkin?host=verify&seq=0')"
echo "  HTTP checkin: ${C1}"
echo "${C1}" | grep -q '\[HTTP 200\]'

C2="$(curl -sS -m 5 -o /dev/null -w 'HTTP %{http_code} bytes=%{size_download}' 'http://portal.corp-lab.example/docs/onboarding.html')"
echo "  HTTP portal:  ${C2}"
echo "${C2}" | grep -q 'HTTP 200'

C3="$(curl -sS -m 5 -o /dev/null -w 'HTTP %{http_code} bytes=%{size_download}' -A 'Debian APT-HTTP/1.3 (2.7.14)' 'http://updates.corp-lab.example/dists/noble/InRelease')"
echo "  HTTP updates: ${C3}"
echo "${C3}" | grep -q 'HTTP 200'
REMOTE_CHK
done

echo ""
echo "TRAFFIC_START_UTC=${TRAFFIC_START_UTC}"
echo "All c2srv, wkstn1, and wkstn2 services verified active."
