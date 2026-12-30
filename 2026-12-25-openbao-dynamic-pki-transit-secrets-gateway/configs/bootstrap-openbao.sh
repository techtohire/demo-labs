#!/bin/sh
set -eu
export BAO_ADDR="http://172.16.132.10:8200"
export BAO_TOKEN="lab-root-token"

# Wait for OpenBao readiness
for i in $(seq 1 20); do
  if /usr/local/bin/bao status >/dev/null 2>&1; then break; fi
  sleep 0.5
done

# 1. Enable PKI secrets engine & generate internal Root CA + netops-role
/usr/local/bin/bao secrets enable pki >/dev/null 2>&1 || true
/usr/local/bin/bao write pki/root/generate/internal common_name="Corp NetOps Internal CA" ttl=8760h >/dev/null
/usr/local/bin/bao write pki/roles/netops-role allowed_domains="corp.internal" allow_subdomains=true max_ttl="1h" >/dev/null

# 2. Enable Transit Encryption-as-a-Service & create netops-bgp-key
/usr/local/bin/bao secrets enable transit >/dev/null 2>&1 || true
/usr/local/bin/bao write -f transit/keys/netops-bgp-key >/dev/null

# 3. Write protected admin secret into KV v2
/usr/local/bin/bao kv put secret/admin-root-keys master_key="TOP-SECRET-ADMIN-KEY" >/dev/null

# 4. Load least-privilege HCL policy & mint deterministic workload token
/usr/local/bin/bao policy write netops-app /etc/openbao/netops-app-policy.hcl >/dev/null
/usr/local/bin/bao token create -policy=netops-app -id="netops-workload-token" -ttl=2h -orphan >/dev/null 2>&1 || true
echo "OpenBao PKI + Transit + HCL Policy bootstrapped cleanly!"
