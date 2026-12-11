#!/usr/bin/env bash
set -euo pipefail

# Throwaway lab PKI generator for the tls.lab TLS 1.3 lesson lab.
# NEVER reuse these keys or certificates outside this isolated Docker lab.

CERT_DIR="/certs"
mkdir -p "${CERT_DIR}"

if [[ "${1:-}" != "--force" && -f "${CERT_DIR}/server.crt" && -f "${CERT_DIR}/ca.crt" && -f "${CERT_DIR}/wrong-ca.crt" ]]; then
  echo "[lab] Existing throwaway lab certificates found in ${CERT_DIR}. Pass --force to regenerate."
  exit 0
fi

echo "[lab] Generating throwaway Lab Root CA (tls.lab)..."
openssl genrsa -out "${CERT_DIR}/ca.key" 2048 2>/dev/null
openssl req -x509 -new -nodes \
  -key "${CERT_DIR}/ca.key" \
  -sha256 -days 365 \
  -subj "/CN=tls.lab Lab Root CA/O=TLS 1.3 Lab Fixture/C=US" \
  -addext "basicConstraints=critical,CA:TRUE" \
  -addext "keyUsage=critical,keyCertSign,cRLSign" \
  -out "${CERT_DIR}/ca.crt"

echo "[lab] Generating throwaway Server Key and CSR (server.tls.lab)..."
openssl genrsa -out "${CERT_DIR}/server.key" 2048 2>/dev/null
openssl req -new \
  -key "${CERT_DIR}/server.key" \
  -subj "/CN=server.tls.lab/O=TLS 1.3 Lab Fixture/C=US" \
  -out "${CERT_DIR}/server.csr"

cat > "${CERT_DIR}/server.ext" <<'EOF'
basicConstraints=CA:FALSE
keyUsage=critical,digitalSignature
extendedKeyUsage=serverAuth
subjectAltName=DNS:server.tls.lab,IP:198.51.100.10
EOF

echo "[lab] Signing server.tls.lab certificate with Lab Root CA..."
openssl x509 -req \
  -in "${CERT_DIR}/server.csr" \
  -CA "${CERT_DIR}/ca.crt" \
  -CAkey "${CERT_DIR}/ca.key" \
  -CAcreateserial \
  -out "${CERT_DIR}/server.crt" \
  -days 365 -sha256 \
  -extfile "${CERT_DIR}/server.ext" 2>/dev/null

cat "${CERT_DIR}/server.crt" "${CERT_DIR}/ca.crt" > "${CERT_DIR}/server-chain.pem"

echo "[lab] Generating unrelated throwaway Wrong CA (for Exercise 5 failure test)..."
openssl genrsa -out "${CERT_DIR}/wrong-ca.key" 2048 2>/dev/null
openssl req -x509 -new -nodes \
  -key "${CERT_DIR}/wrong-ca.key" \
  -sha256 -days 365 \
  -subj "/CN=untrusted.lab Wrong Root CA/O=TLS 1.3 Lab Negative Fixture/C=US" \
  -addext "basicConstraints=critical,CA:TRUE" \
  -addext "keyUsage=critical,keyCertSign,cRLSign" \
  -out "${CERT_DIR}/wrong-ca.crt"

chmod 644 "${CERT_DIR}"/*.crt "${CERT_DIR}"/*.pem "${CERT_DIR}"/*.csr "${CERT_DIR}"/*.ext
chmod 600 "${CERT_DIR}"/*.key

echo "[lab] Done. Generated files in ${CERT_DIR}:"
ls -la "${CERT_DIR}"
