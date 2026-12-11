# Fictional NetOps Lab Fixtures

All files in this directory are strictly fictional test data for the local Open Interpreter (`qwen3:8b`) sandbox demo. Every address belongs to RFC 5737 documentation/TEST-NET blocks (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`) and every hostname uses the reserved `.example` TLD (`*.lab.example`).

## Fixture Index

### 1. `resolv.lab.conf`
- **Purpose:** Fictional lab resolver file with three intentional syntax/data defects for Open Interpreter to detect and remediate in place.
- **Intentional defects:**
  1. Line 5: `namserver 192.0.2.53` — misspelled directive (`namserver` instead of `nameserver`).
  2. Line 7: `nameserver 198.51.100.53` — exact duplicate of line 6.
  3. Line 8: `nameserver 203.0.113.999` — malformed IPv4 address (final octet `999` exceeds `255`).
- **Expected remediation:**
  - Fix `namserver 192.0.2.53` to `nameserver 192.0.2.53`.
  - Remove the duplicate `nameserver 198.51.100.53` line (keep one).
  - Remove the invalid `nameserver 203.0.113.999` line.
  - Preserve `domain lab.example`, `search lab.example netops.lab.example`, and `options timeout:2 attempts:3`.
  - Final valid `nameserver` entries: `192.0.2.53` and `198.51.100.53` (2 unique valid entries, 0 typos, 0 malformed IPs).

### 2. `routes.json`
- **Purpose:** Compact fictional routing table for `rtr-edge-01.lab.example` (table `main`) for Open Interpreter to inspect and summarize.
- **Expected summary facts:**
  - **Total routes:** 7
  - **By interface:** `eth0` (3 routes: `192.0.2.0/26`, `192.0.2.64/26`, `192.0.2.128/25`), `eth1` (2 routes: `198.51.100.0/25`, `198.51.100.128/25`), `wg0` (2 routes: `203.0.113.0/26`, `203.0.113.64/26`)
  - **By protocol:** `connected` (2), `static` (2), `ospf` (2), `bgp` (1)
  - **Metrics:** lowest `10` (connected routes on `eth0` and `eth1`), highest `250` (`203.0.113.64/26` via `203.0.113.1` on `wg0`, `bgp`)

### 3. `subnets.json`
- **Purpose:** Compact fictional IPAM subnet inventory (`netops-lab-ipam`, 8 allocations) containing one intentional duplicate CIDR allocation across two sites/VLANs.
- **Intentional defect:**
  - **Duplicate subnet:** `198.51.100.64/26` is allocated twice:
    - `alloc-05`: `site-alpha.lab.example`, `VLAN-210` (`app-workers`)
    - `alloc-07`: `site-beta.lab.example`, `VLAN-310` (`staging-web`)
- **Expected answer:**
  - Identify `198.51.100.64/26` as the sole duplicate subnet, naming both conflicting entries (`alloc-05` / `VLAN-210` / `site-alpha.lab.example` / `app-workers` and `alloc-07` / `VLAN-310` / `site-beta.lab.example` / `staging-web`).
  - No other subnets overlap or duplicate (7 unique CIDRs across 8 entries).
