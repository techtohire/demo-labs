#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
mkdir -p certs
cd certs
ca=$(mktemp -d)
trap 'rm -rf "$ca"' EXIT
dn=/C=US/L=California/O=Wazuh/OU=Wazuh
openssl req -x509 -newkey rsa:3072 -nodes -days 365 -subj "$dn/CN=Lab CA" \
  -keyout "$ca/key" -out root-ca.pem 2>"$ca/log" || { cat "$ca/log"; exit 1; }
for name in admin wazuh.indexer wazuh.manager wazuh.dashboard suspicious.test; do
  openssl genpkey -algorithm RSA -out "$name-key.pem" 2>"$ca/log"
  openssl req -new -key "$name-key.pem" -subj "$dn/CN=$name" -out "$ca/request"
  echo "subjectAltName=DNS:$name,IP:127.0.0.1" > "$ca/ext"
  openssl x509 -req -in "$ca/request" -CA root-ca.pem -CAkey "$ca/key" \
    -set_serial "0x$(openssl rand -hex 16)" -days 180 -extfile "$ca/ext" -out "$name.pem"
  openssl verify -CAfile root-ca.pem "$name.pem"
done
# Non-root image processes need read access via individual file mounts.
# Keep the enclosing directory private on Linux.
chmod 700 .
chmod 644 *.pem
