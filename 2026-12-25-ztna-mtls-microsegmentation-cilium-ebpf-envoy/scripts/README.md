# Practice Scripts — Zero Trust Network Access (ZTNA) & mTLS Microsegmentation with Cilium eBPF & Envoy

This folder contains runnable Zero Trust policy, mTLS proxy, SPIFFE/SPIRE identity, and 4-layer troubleshooting scripts matching the Network Technician deep dive.

## Files

- `cilium/l4-l7-zero-trust-policy.yaml`: CiliumNetworkPolicy implementing namespace default-deny, DNS-aware FQDN egress, cryptographic pod identity matching, mutual authentication (`authentication.mode: required`), and L7 HTTP method/path allowlisting (`GET /v1/ledger/balance`, `POST /v1/ledger/commit`).
- `envoy/ztna-mtls-proxy.yaml`: Envoy TLS 1.3 mTLS listener enforcing `require_client_certificate: true`, exact SPIFFE URI SAN verification (`spiffe://prod.internal/ns/payments/sa/checkout-api`), and Envoy HTTP RBAC enforcement.
- `spire/workload-registration.sh`: Registers short-lived 1-hour X.509 SVID entries in SPIRE Server bound to Kubernetes namespace and service account selectors.
- `verify-ztna-microseg.sh`: 4-layer troubleshooting script covering Cilium eBPF identity/policy maps, OpenSSL TLS 1.3 SPIFFE SAN inspection, Hubble real-time L3/L4/L7 dropped flow telemetry, and Envoy RBAC/TLS stats.

## Offline Validation

```bash
python3 -c "import yaml, glob; [list(yaml.safe_load_all(open(f))) for f in glob.glob('cilium/*.yaml') + glob.glob('envoy/*.yaml')]; print('YAML OK')"
bash -n spire/workload-registration.sh verify-ztna-microseg.sh
```
