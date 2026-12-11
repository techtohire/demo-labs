#!/usr/bin/env bash
# Official OpenWISP loopback-only installation script for Ubuntu 24.04 LTS VM
# Follows https://openwisp.io/docs/stable/ansible/user/quickstart.html
set -euo pipefail

WORKDIR="${HOME}/openwisp2-ansible-playbook"
CREDS_FILE="${HOME}/.openwisp-lab-creds"

echo "[1/5] Installing Python venv prerequisites..."
sudo apt-get update -qq
sudo apt-get install -y -qq python3-venv python3-pip curl iproute2

echo "[2/5] Installing Ansible and official openwisp.openwisp2 role..."
mkdir -p "${WORKDIR}"
cd "${WORKDIR}"
python3 -m venv .venv
# shellcheck disable=SC1091
source .venv/bin/activate
pip install --upgrade pip -q
pip install "ansible>=9.0" "Jinja2>=3.1" -q
ansible-galaxy install openwisp.openwisp2
ansible-galaxy collection install "community.general>=3.6.0" ansible.posix

echo "[3/5] Writing local inventory and playbook..."
cat > hosts <<'EOF'
[openwisp2]
localhost ansible_connection=local
EOF

cat > playbook.yml <<'EOF'
- hosts: openwisp2
  become: true
  roles:
    - openwisp.openwisp2
  vars:
    openwisp2_default_from_email: "openwisp@lab.internal"
    openwisp2_monitoring: true
    openwisp2_network_topology: true
    openwisp2_postfix_install: false
    openwisp2_install_ntp: false
    openwisp2_nginx_ipv6: false
    openwisp2_allowed_hosts:
      - "127.0.0.1"
      - "localhost"
      - "openwisp-lab.local"
    openwisp2_extra_django_settings:
      CSRF_TRUSTED_ORIGINS:
        - "https://127.0.0.1:18443"
        - "https://localhost:18443"
        - "https://127.0.0.1"
        - "https://localhost"
EOF

echo "[4/5] Running official OpenWISP Ansible playbook..."
ansible-playbook -i hosts playbook.yml

echo "[5/5] Binding Nginx and InfluxDB strictly to 127.0.0.1 and setting lab-only password..."
NGINX_CONF="$(readlink -f /etc/nginx/sites-enabled/* | head -n 1)"
sudo sed -i -E 's/listen[[:space:]]+443/listen 127.0.0.1:443/g; s/listen[[:space:]]+80/listen 127.0.0.1:80/g' "${NGINX_CONF}"
sudo nginx -t
sudo systemctl restart nginx

if grep -qE '^[[:space:]]*#?[[:space:]]*bind-address[[:space:]]*=[[:space:]]*":8086"' /etc/influxdb/influxdb.conf; then
  sudo sed -i -E 's|^[[:space:]]*#?[[:space:]]*bind-address[[:space:]]*=[[:space:]]*":8086"|  bind-address = "127.0.0.1:8086"|' /etc/influxdb/influxdb.conf
else
  sudo sed -i '/^\[http\]/a \  bind-address = "127.0.0.1:8086"' /etc/influxdb/influxdb.conf
fi
sudo systemctl restart influxdb

umask 077
LAB_PASS="$(python3 -c 'import secrets; print("OwLab!" + secrets.token_urlsafe(14))')"
cat > "${CREDS_FILE}" <<EOF
OPENWISP_USER=admin
OPENWISP_PASS=${LAB_PASS}
EOF
chmod 600 "${CREDS_FILE}"

sudo -u www-data /opt/openwisp2/env/bin/python /opt/openwisp2/manage.py shell -c "
from django.contrib.auth import get_user_model
User = get_user_model()
u = User.objects.get(username='admin')
u.set_password('${LAB_PASS}')
u.save()
"

echo "OpenWISP installation complete. Credentials stored in ${CREDS_FILE} (mode 600)."
echo "Connect via loopback SSH tunnel: ssh -N -L 127.0.0.1:18443:127.0.0.1:443 <user>@<vm-ip>"
