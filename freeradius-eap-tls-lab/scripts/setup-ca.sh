#!/usr/bin/env bash
# =============================================================================
# FreeRADIUS EAP-TLS Lab — Throwaway PKI & CRL Generator
# =============================================================================
# Generates a complete, self-contained, throwaway OpenSSL PKI under ./certs/
# (which is gitignored and never committed):
#
#   1. Lab Root CA           (CN=Lab Root CA)
#   2. FreeRADIUS Server     (CN=radius.lab.local, EKU=serverAuth)
#   3. Valid Client          (CN=client-valid@lab.local, EKU=clientAuth)
#   4. Revoked Client        (CN=client-revoked@lab.local, EKU=clientAuth)
#      - Immediately revoked in the Lab CA database (reason: keyCompromise)
#      - PEM CRL generated and hashed (<hash>.r0) alongside the CA (<hash>.0)
#        in certs/ca-store/ for FreeRADIUS OpenSSL CRL verification
#   5. Separate Untrusted CA (CN=Untrusted Rogue CA) + Untrusted Client
#      (CN=client-untrusted@untrusted.local, EKU=clientAuth)
#
# CREDENTIALS & PERMISSIONS NOTE:
#   - All private keys are unencrypted (-nodes) 2048-bit RSA throwaway lab
#     fixtures generated fresh on each run. There are NO real credentials here.
#   - Server and client throwaway private keys are chmod 0644 (not 0777) so
#     bind-mounted containers running with `cap_drop: [ALL]` (no CAP_DAC_OVERRIDE)
#     can read host-owned fixture files cleanly without root capabilities.
#   - CA private keys stay in certs/ca/ and certs/untrusted-ca/ with chmod 0600
#     and are NEVER mounted into any container.
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
CERTS_DIR="${REPO_ROOT}/certs"

CA_DIR="${CERTS_DIR}/ca"
CA_STORE_DIR="${CERTS_DIR}/ca-store"
SERVER_DIR="${CERTS_DIR}/server"
CLIENTS_DIR="${CERTS_DIR}/clients"
UNTRUSTED_DIR="${CERTS_DIR}/untrusted-ca"

echo "==> Recreating throwaway lab PKI in ${CERTS_DIR}"
rm -rf "${CERTS_DIR}"
mkdir -p "${CA_DIR}/newcerts" "${CA_STORE_DIR}" "${SERVER_DIR}" "${CLIENTS_DIR}" "${UNTRUSTED_DIR}"

# Initialize OpenSSL CA database for the Lab Root CA
touch "${CA_DIR}/index.txt"
echo "1000" > "${CA_DIR}/crlnumber"
# Use a fresh random 16-byte hex serial on every run so clean rebuilds issue new serials
openssl rand -hex 16 > "${CA_DIR}/serial"

# Write OpenSSL CA configuration for the Lab Root CA
cat > "${CA_DIR}/openssl.cnf" <<EOF
[ ca ]
default_ca = lab_ca

[ lab_ca ]
dir               = ${CA_DIR}
certs             = \$dir
crl_dir           = \$dir
new_certs_dir     = \$dir/newcerts
database          = \$dir/index.txt
serial            = \$dir/serial
crlnumber         = \$dir/crlnumber
private_key       = \$dir/ca.key
certificate       = \$dir/ca.crt
crl               = \$dir/ca.crl
default_days      = 365
default_crl_days  = 30
default_md        = sha256
preserve          = no
policy            = policy_loose
unique_subject    = no
copy_extensions   = copy
crl_extensions    = crl_ext

[ policy_loose ]
countryName             = optional
stateOrProvinceName     = optional
localityName            = optional
organizationName        = optional
organizationalUnitName  = optional
commonName              = supplied
emailAddress            = optional

[ req ]
default_bits        = 2048
distinguished_name  = req_dn
string_mask         = utf8only
default_md          = sha256

[ req_dn ]
commonName = Common Name

[ v3_ca ]
subjectKeyIdentifier   = hash
authorityKeyIdentifier = keyid:always,issuer
basicConstraints       = critical, CA:true
keyUsage               = critical, digitalSignature, cRLSign, keyCertSign

[ v3_server ]
basicConstraints       = critical, CA:FALSE
subjectKeyIdentifier   = hash
authorityKeyIdentifier = keyid,issuer:always
keyUsage               = critical, digitalSignature, keyEncipherment
extendedKeyUsage       = serverAuth
subjectAltName         = DNS:radius.lab.local,DNS:freeradius,IP:172.29.181.10

[ v3_client ]
basicConstraints       = critical, CA:FALSE
subjectKeyIdentifier   = hash
authorityKeyIdentifier = keyid,issuer:always
keyUsage               = critical, digitalSignature
extendedKeyUsage       = clientAuth

[ crl_ext ]
authorityKeyIdentifier = keyid:always
EOF

# -----------------------------------------------------------------------------
# 1. Lab Root CA (unencrypted throwaway key)
# -----------------------------------------------------------------------------
echo "==> Generating Lab Root CA (CN=Lab Root CA)"
openssl req -x509 -new -nodes -newkey rsa:2048 \
    -config "${CA_DIR}/openssl.cnf" \
    -extensions v3_ca \
    -days 3650 \
    -subj "/O=FreeRADIUS EAP-TLS Lab/CN=Lab Root CA" \
    -keyout "${CA_DIR}/ca.key" \
    -out "${CA_DIR}/ca.crt" \
    2>/dev/null

# -----------------------------------------------------------------------------
# 2. FreeRADIUS Server Certificate (signed by Lab CA)
# -----------------------------------------------------------------------------
echo "==> Issuing FreeRADIUS server certificate (CN=radius.lab.local)"
openssl req -new -nodes -newkey rsa:2048 \
    -subj "/O=FreeRADIUS EAP-TLS Lab/CN=radius.lab.local" \
    -keyout "${SERVER_DIR}/server.key" \
    -out "${SERVER_DIR}/server.csr" \
    2>/dev/null

openssl ca -batch \
    -config "${CA_DIR}/openssl.cnf" \
    -extensions v3_server \
    -in "${SERVER_DIR}/server.csr" \
    -out "${SERVER_DIR}/server.crt" \
    2>/dev/null
rm -f "${SERVER_DIR}/server.csr"

# -----------------------------------------------------------------------------
# 3. Valid Client Certificate (signed by Lab CA)
# -----------------------------------------------------------------------------
echo "==> Issuing valid client certificate (CN=client-valid@lab.local)"
openssl req -new -nodes -newkey rsa:2048 \
    -subj "/O=FreeRADIUS EAP-TLS Lab/CN=client-valid@lab.local" \
    -addext "subjectAltName=email:client-valid@lab.local" \
    -keyout "${CLIENTS_DIR}/client-valid.key" \
    -out "${CLIENTS_DIR}/client-valid.csr" \
    2>/dev/null

openssl ca -batch \
    -config "${CA_DIR}/openssl.cnf" \
    -extensions v3_client \
    -in "${CLIENTS_DIR}/client-valid.csr" \
    -out "${CLIENTS_DIR}/client-valid.crt" \
    2>/dev/null
rm -f "${CLIENTS_DIR}/client-valid.csr"

# -----------------------------------------------------------------------------
# 4. Revoked Client Certificate (signed by Lab CA, then immediately revoked)
# -----------------------------------------------------------------------------
echo "==> Issuing revoked client certificate (CN=client-revoked@lab.local)"
openssl req -new -nodes -newkey rsa:2048 \
    -subj "/O=FreeRADIUS EAP-TLS Lab/CN=client-revoked@lab.local" \
    -addext "subjectAltName=email:client-revoked@lab.local" \
    -keyout "${CLIENTS_DIR}/client-revoked.key" \
    -out "${CLIENTS_DIR}/client-revoked.csr" \
    2>/dev/null

openssl ca -batch \
    -config "${CA_DIR}/openssl.cnf" \
    -extensions v3_client \
    -in "${CLIENTS_DIR}/client-revoked.csr" \
    -out "${CLIENTS_DIR}/client-revoked.crt" \
    2>/dev/null
rm -f "${CLIENTS_DIR}/client-revoked.csr"

echo "==> Revoking client-revoked@lab.local and generating Lab CA CRL"
openssl ca -batch \
    -config "${CA_DIR}/openssl.cnf" \
    -revoke "${CLIENTS_DIR}/client-revoked.crt" \
    -crl_reason keyCompromise \
    2>/dev/null

openssl ca -batch \
    -config "${CA_DIR}/openssl.cnf" \
    -gencrl \
    -out "${CA_DIR}/ca.crl" \
    2>/dev/null

# -----------------------------------------------------------------------------
# 5. Populate certs/ca-store/ with CA cert, CRL, and OpenSSL hash symlinks
#    FreeRADIUS OpenSSL ca_path requires <hash>.0 (CA) and <hash>.r0 (CRL).
#    CA private keys are NOT placed here and are never mounted in containers.
# -----------------------------------------------------------------------------
cp "${CA_DIR}/ca.crt" "${CA_STORE_DIR}/ca.crt"
cp "${CA_DIR}/ca.crl" "${CA_STORE_DIR}/ca.crl"

CA_HASH="$(openssl x509 -hash -noout -in "${CA_STORE_DIR}/ca.crt")"
CRL_HASH="$(openssl crl -hash -noout -in "${CA_STORE_DIR}/ca.crl")"
ln -sfn "ca.crt" "${CA_STORE_DIR}/${CA_HASH}.0"
ln -sfn "ca.crl" "${CA_STORE_DIR}/${CRL_HASH}.r0"

# -----------------------------------------------------------------------------
# 6. Separate Throwaway Untrusted CA + Untrusted Client Certificate
# -----------------------------------------------------------------------------
echo "==> Generating separate Untrusted CA and untrusted client certificate"
openssl req -x509 -new -nodes -newkey rsa:2048 \
    -days 3650 \
    -subj "/O=Untrusted External CA/CN=Untrusted Rogue CA" \
    -addext "basicConstraints=critical,CA:TRUE" \
    -addext "keyUsage=critical,digitalSignature,cRLSign,keyCertSign" \
    -keyout "${UNTRUSTED_DIR}/untrusted-ca.key" \
    -out "${UNTRUSTED_DIR}/untrusted-ca.crt" \
    2>/dev/null

cat > "${UNTRUSTED_DIR}/client-ext.cnf" <<EOF
basicConstraints       = critical, CA:FALSE
subjectKeyIdentifier   = hash
authorityKeyIdentifier = keyid,issuer:always
keyUsage               = critical, digitalSignature
extendedKeyUsage       = clientAuth
subjectAltName         = email:client-untrusted@untrusted.local
EOF

openssl req -new -nodes -newkey rsa:2048 \
    -subj "/O=Untrusted External CA/CN=client-untrusted@untrusted.local" \
    -keyout "${CLIENTS_DIR}/client-untrusted.key" \
    -out "${CLIENTS_DIR}/client-untrusted.csr" \
    2>/dev/null

openssl x509 -req \
    -in "${CLIENTS_DIR}/client-untrusted.csr" \
    -CA "${UNTRUSTED_DIR}/untrusted-ca.crt" \
    -CAkey "${UNTRUSTED_DIR}/untrusted-ca.key" \
    -CAcreateserial \
    -days 365 \
    -sha256 \
    -extfile "${UNTRUSTED_DIR}/client-ext.cnf" \
    -out "${CLIENTS_DIR}/client-untrusted.crt" \
    2>/dev/null
rm -f "${CLIENTS_DIR}/client-untrusted.csr"

# -----------------------------------------------------------------------------
# 7. Set explicit permissions (no chmod 777)
# -----------------------------------------------------------------------------
chmod 0755 "${CERTS_DIR}" "${CA_DIR}" "${CA_STORE_DIR}" "${SERVER_DIR}" "${CLIENTS_DIR}" "${UNTRUSTED_DIR}"
chmod 0600 "${CA_DIR}/ca.key" "${UNTRUSTED_DIR}/untrusted-ca.key"
chmod 0644 "${CA_DIR}/ca.crt" "${CA_DIR}/ca.crl" "${UNTRUSTED_DIR}/untrusted-ca.crt"
chmod 0644 "${CA_STORE_DIR}/ca.crt" "${CA_STORE_DIR}/ca.crl"
# Throwaway lab server/client keys are 0644 so containers with cap_drop: [ALL]
# (no CAP_DAC_OVERRIDE) can read host-mounted fixtures without elevated privileges.
chmod 0644 "${SERVER_DIR}/server.crt" "${SERVER_DIR}/server.key"
chmod 0644 "${CLIENTS_DIR}"/*.crt "${CLIENTS_DIR}"/*.key

echo "==> PKI generation complete:"
echo "    Lab CA hash:         ${CA_HASH} (${CA_STORE_DIR}/${CA_HASH}.0 -> ca.crt)"
echo "    Lab CRL hash:        ${CRL_HASH} (${CA_STORE_DIR}/${CRL_HASH}.r0 -> ca.crl)"
echo "    Server cert serial:  $(openssl x509 -noout -serial -in "${SERVER_DIR}/server.crt" | cut -d= -f2)"
echo "    Valid client serial: $(openssl x509 -noout -serial -in "${CLIENTS_DIR}/client-valid.crt" | cut -d= -f2)"
echo "    Revoked cert serial: $(openssl x509 -noout -serial -in "${CLIENTS_DIR}/client-revoked.crt" | cut -d= -f2)"
echo "    Untrusted serial:    $(openssl x509 -noout -serial -in "${CLIENTS_DIR}/client-untrusted.crt" | cut -d= -f2)"
