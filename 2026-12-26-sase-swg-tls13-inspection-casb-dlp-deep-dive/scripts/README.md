# Practice Scripts — SASE & Secure Web Gateway (SWG): TLS 1.3 Inspection, CASB & Inline DLP

This folder contains runnable SASE traffic-steering, TLS 1.3 inspection bypass, CASB tenant-control, inline DLP simulator, and 4-layer troubleshooting scripts.

## Files

- `pac/sase-edge-steering.pac`: Enterprise PAC steering rule bypassing RFC 1918, local IdP auth, and real-time Zoom/Teams media while steering web traffic to the nearest Anycast SASE PoP.
- `tls-bypass/tls-inspection-policy.yaml`: Declarative TLS 1.3 decryption policy enforcing OCSP stapling checks, HIPAA/banking & certificate-pinned bypasses, CASB tenant-restriction header injection (`X-GoogApps-Allowed-Domains`, `Restrict-Access-To-Tenants`), and inline DLP detectors.
- `dlp_scanner.py`: Offline Python simulator verifying certificate-pinned bypasses, CASB header injection, Luhn credit card PAN detection, and AWS `AKIA` key leak blocking (`python3 dlp_scanner.py --self-test`).
- `verify-sase-tls.sh`: 4-layer OpenSSL TLS 1.3 certificate chain, bypass verification, and DLP self-test playbook.
