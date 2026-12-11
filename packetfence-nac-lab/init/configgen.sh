#!/usr/bin/env bash
set -euo pipefail

echo "=== [pf-configgen] Reloading pfconfig and generating PacketFence v15.2.0 runtime configs ==="

PF_DIR="/usr/local/pf"
PERL_INC="-I${PF_DIR}/lib -I${PF_DIR}/lib_perl/lib/perl5"

# Wait for pfconfig TCP socket to answer
echo "[pf-configgen] Waiting for pfconfig at ${PFCONFIG_TCP_HOST:-pfconfig}:${PFCONFIG_TCP_PORT:-44444}..."
for i in $(seq 1 60); do
  if perl -MIO::Socket::INET -e 'exit(IO::Socket::INET->new(PeerAddr => $ENV{PFCONFIG_TCP_HOST} || "pfconfig", PeerPort => $ENV{PFCONFIG_TCP_PORT} || 44444, Timeout => 2) ? 0 : 1)'; then
    break
  fi
  sleep 2
done

# 1. Reload pfconfig from conf/ + MariaDB
echo "[pf-configgen] Running pfcmd configreload hard..."
"${PF_DIR}/bin/pfcmd" configreload hard || true

# 2. Run PacketFence's native config generators
for mgr in \
  pf::services::manager::api_frontend \
  pf::services::manager::httpd_admin_dispatcher \
  pf::services::manager::httpd_aaa \
  pf::services::manager::httpd_portal \
  pf::services::manager::radiusd \
  pf::services::manager::haproxy_admin \
  pf::services::manager::haproxy_portal; do
  echo "[pf-configgen] Generating config via ${mgr}..."
  perl ${PERL_INC} "-M${mgr}" -e "${mgr}->new()->generateConfig()" || echo "[pf-configgen] WARN: ${mgr} returned non-zero (will verify/patch generated file)"
done

# 3. Ensure Apache httpd.aaa listens on 0.0.0.0:7070 inside pf-net
AAA_CONF="${PF_DIR}/var/conf/httpd.conf.d/httpd.aaa"
if [ -f "${AAA_CONF}" ]; then
  sed -i -E 's/^Listen[[:space:]]+[^[:space:]]+:7070/Listen 0.0.0.0:7070/g' "${AAA_CONF}"
  sed -i -E 's/<VirtualHost[[:space:]]+[^:>]+:7070>/<VirtualHost *:7070>/g' "${AAA_CONF}"
  # Avoid systemd_module warning/failure when running without host systemd
  sed -i -E '/mod_systemd\.so/d' "${AAA_CONF}"
fi

# 4. Ensure Apache httpd.portal listens on 0.0.0.0:80 and 0.0.0.0:1444 inside pf-net
PORTAL_CONF="${PF_DIR}/var/conf/httpd.conf.d/httpd.portal"
if [ -f "${PORTAL_CONF}" ]; then
  sed -i -E 's/^Listen[[:space:]]+[^[:space:]]+:80$/Listen 0.0.0.0:80/g' "${PORTAL_CONF}"
  sed -i -E 's/^Listen[[:space:]]+[^[:space:]]+:1444$/Listen 0.0.0.0:1444/g' "${PORTAL_CONF}"
  sed -i -E 's/<VirtualHost[[:space:]]+[^:>]+:80>/<VirtualHost *:80>/g' "${PORTAL_CONF}"
  sed -i -E 's/<VirtualHost[[:space:]]+[^:>]+:1444>/<VirtualHost *:1444>/g' "${PORTAL_CONF}"
  sed -i -E '/mod_systemd\.so/d' "${PORTAL_CONF}"
fi

# 5. Write Compose-ready HAProxy Admin config (TLS on :1443 -> api-frontend:9999 & httpd.admin_dispatcher:8890/8891)
#    This replaces host-network 127.0.0.1 / management-IP bindings with pf-net container DNS names.
cat > "${PF_DIR}/var/conf/haproxy-admin.conf" <<'EOF'
global
    maxconn 4000
    log stdout local0 info
    tune.ssl.default-dh-param 2048
    ssl-default-bind-options no-sslv3 no-tlsv10 no-tlsv11

defaults
    log global
    mode http
    option httplog
    option dontlognull
    option forwardfor
    timeout connect 10s
    timeout client 60s
    timeout server 120s

listen stats
    bind *:1027
    mode http
    stats enable
    stats uri /stats

frontend admin-https
    bind *:1443 ssl crt /usr/local/pf/conf/ssl/server.pem
    mode http

    acl is_api path_beg /api/
    acl is_portal_preview path_beg /portal_preview/
    acl is_root path /

    http-request redirect location /admin if is_root

    use_backend api-frontend if is_api
    use_backend admin-portal-preview if is_portal_preview
    default_backend admin-static

backend api-frontend
    mode http
    server api-frontend api-frontend:9999 ssl verify none

backend admin-portal-preview
    mode http
    server admin-preview httpd.admin_dispatcher:8890

backend admin-static
    mode http
    server admin-static httpd.admin_dispatcher:8891
EOF

# 6. Write Compose-ready HAProxy Portal config (HTTP :80 & HTTPS :443 -> httpd.portal:80)
cat > "${PF_DIR}/var/conf/haproxy-portal.conf" <<'EOF'
global
    maxconn 4000
    log stdout local0 info
    tune.ssl.default-dh-param 2048
    ssl-default-bind-options no-sslv3 no-tlsv10 no-tlsv11

defaults
    log global
    mode http
    option httplog
    option dontlognull
    option forwardfor
    timeout connect 10s
    timeout client 60s
    timeout server 120s

listen stats
    bind *:1025
    mode http
    stats enable
    stats uri /stats

frontend portal-http
    bind *:80
    mode http
    http-request set-header X-Forwarded-For-Packetfence 192.0.2.102 unless { req.hdr(X-Forwarded-For-Packetfence) -m found }
    default_backend portal-backend

frontend portal-https
    bind *:443 ssl crt /usr/local/pf/conf/ssl/server.pem
    mode http
    http-request set-header X-Forwarded-For-Packetfence 192.0.2.102 unless { req.hdr(X-Forwarded-For-Packetfence) -m found }
    default_backend portal-backend

backend portal-backend
    mode http
    server portal1 httpd.portal:80
EOF

# 7. Ensure FreeRADIUS auth.conf listens on * port 1812, enables status virtual server,
#    points REST at http://httpd.aaa:7070, and enables PAP local-auth password verification
#    for non-MAC User-Name requests (e.g. radtest labuser1) while preserving PacketFence
#    MAB + post-auth REST VLAN policy evaluation.
if [ -f "${PF_DIR}/raddb/sites-available/status" ] && [ ! -e "${PF_DIR}/raddb/sites-enabled/status" ]; then
  ln -sf ../sites-available/status "${PF_DIR}/raddb/sites-enabled/status"
fi
if [ -f "${PF_DIR}/raddb/auth.conf" ]; then
  sed -i -E 's/^[[:space:]]*ipaddr[[:space:]]*=.*/\tipaddr = */g' "${PF_DIR}/raddb/auth.conf"
  sed -i -E 's/rpc_host[[:space:]]*=.*/rpc_host = httpd.aaa/g' "${PF_DIR}/raddb/auth.conf"
  sed -i -E 's/rpc_port[[:space:]]*=.*/rpc_port = 7070/g' "${PF_DIR}/raddb/auth.conf"
  sed -i -E 's/rpc_proto[[:space:]]*=.*/rpc_proto = http/g' "${PF_DIR}/raddb/auth.conf"
fi

# Ensure raddb/sites-enabled/packetfence verifies PAP password via packetfence-local-auth (pflocal SQL)
# when User-Password is present and User-Name is NOT a MAC address (i.e. user auth via radtest/PAP),
# while MAC-address User-Names proceed through PacketFence MAB -> post-auth REST -> httpd.aaa!
PF_SITE="${PF_DIR}/raddb/sites-enabled/packetfence"
if [ -f "${PF_SITE}" ] && ! grep -q "PF_LAB_PAP_USER_AUTH" "${PF_SITE}"; then
  python3 - "${PF_SITE}" <<'PY'
import sys, pathlib
p = pathlib.Path(sys.argv[1])
txt = p.read_text()
old = """\t\t# Accept any non-eap request and send it to the packetfence module for authorization
\t\tif ( !EAP-Message && "%{%{Control:Auth-type}:-No-MS_CHAP}" != "MS-CHAP") {
\t\t\tupdate {
\t\t\t\t&control:Auth-Type := Accept
\t\t\t}
\t\t}"""
new = """\t\t# PF_LAB_PAP_USER_AUTH:
\t\t# Non-EAP requests with a MAC-like User-Name (MAB) go straight to Accept -> post-auth REST (httpd.aaa).
\t\t# Non-EAP requests with a non-MAC User-Name + User-Password (e.g. local authenticator substitute radtest)
\t\t# are verified against PacketFence's local SQL password table via packetfence-local-auth + pap!
\t\tif ( !EAP-Message && "%{%{Control:Auth-type}:-No-MS_CHAP}" != "MS-CHAP") {
\t\t\tif ( &User-Password && &User-Name !~ /^([0-9a-fA-F]{2}[:-]?){5}[0-9a-fA-F]{2}$/ ) {
\t\t\t\tpacketfence-local-auth
\t\t\t\tif ( notfound ) {
\t\t\t\t\treject
\t\t\t\t}
\t\t\t}
\t\t\telse {
\t\t\t\tupdate {
\t\t\t\t\t&control:Auth-Type := Accept
\t\t\t\t}
\t\t\t}
\t\t}"""
if old in txt:
    p.write_text(txt.replace(old, new, 1))
    print("[pf-configgen] Patched packetfence site for PAP user auth + MAB")
else:
    print("[pf-configgen] WARN: expected non-EAP block not found in sites-enabled/packetfence")
PY
fi

# Ensure FreeRADIUS clients.conf uses our lab secret for localhost too
# (so radtest/radclient inside radiusd-auth against 127.0.0.1:1812 uses LabRadiusSecret2026)
if [ -f "${PF_DIR}/raddb/clients.conf" ]; then
  sed -i -E 's/^([[:space:]]*secret[[:space:]]*=[[:space:]]*)testing123/\1LabRadiusSecret2026/g' "${PF_DIR}/raddb/clients.conf"
fi

# Ensure FreeRADIUS clients.conf.inc includes 192.0.2.10, 172.30.0.0/24, and 127.0.0.1
# with shared secret LabRadiusSecret2026
if [ -f "${PF_DIR}/raddb/clients.conf.inc" ]; then
  if ! grep -q "172.30.0.0/24" "${PF_DIR}/raddb/clients.conf.inc"; then
    cat >> "${PF_DIR}/raddb/clients.conf.inc" <<'EOF'

client pf_net_lab {
    ipaddr = 172.30.0.0/24
    secret = LabRadiusSecret2026
    shortname = pf-net-lab
    virtual_server = packetfence
}
EOF
  fi
fi

# Ensure ownership & permissions
chown -R 2025:2025 "${PF_DIR}/var/conf" "${PF_DIR}/var/run" "${PF_DIR}/raddb" "${PF_DIR}/conf" 2>/dev/null || true

echo "=== [pf-configgen] Config generation complete ==="
