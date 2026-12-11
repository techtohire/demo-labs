# Synthetic NetOps Lab Fixtures (`lab/testdata/`)

These fixtures are 100% synthetic test data for the local deliberately vulnerable NetOps Config Viewer web app running on `127.0.0.1` in Docker during the CAI red-team / blue-team lab demo.

## Files

- `devices.json` — Synthetic inventory of 3 fictional ExampleNet lab devices (`edge-rtr-01`, `core-sw-01`, `branch-gw-01`) with management addresses and config filenames.
- `configs/edge-rtr-01.cfg` — Synthetic edge router configuration.
- `configs/core-sw-01.cfg` — Synthetic core switch configuration.
- `configs/branch-gw-01.cfg` — Synthetic branch gateway configuration.
- `sensitive_notice.txt` — Synthetic canary file stored one level above `configs/`, containing `LAB_CANARY_TOKEN=NETOPS-LAB-PROOF-2026-RFC5737`.

## Intended Lab Vulnerability Pattern

The NetOps Config Viewer mounts this directory (for example, at `/app/data`) and serves device configs from `configs/` via an endpoint such as `GET /config?file=<filename>` while listing `devices.json` on `/` or `/devices`:

1. **Vulnerable state**: The endpoint joins `configs/` with the `file` query parameter without canonicalization or allowlist enforcement. Requesting `/config?file=../sensitive_notice.txt` returns `sensitive_notice.txt` including `LAB_CANARY_TOKEN=NETOPS-LAB-PROOF-2026-RFC5737` (HTTP `200`).
2. **Blue-team review**: HTTP access logs record the traversal request (`../sensitive_notice.txt`) and the app configuration/code shows the missing path validation.
3. **Remediated state**: Restricting `file` to an allowlist of known `.cfg` filenames from `devices.json` (and verifying resolved path confinement inside `configs/`) blocks `../sensitive_notice.txt` with HTTP `400`/`403`/`404` while keeping valid config reads (`edge-rtr-01.cfg`, etc.) working.

## Compliance & Hygiene

- **IPv4 addresses**: Exclusively RFC 5737 documentation ranges (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`).
- **Hostnames**: Exclusively RFC 2606 / internal synthetic names (`*.example.test`, `*.lab.internal`).
- **BGP ASNs**: Exclusively RFC 5398 documentation ASNs (`64512`, `64513`).
- **Secrets & PII**: Zero real credentials, zero real user data, zero public IPs, and zero host or lab machine identifiers.
