# NetOps CIDR Audit Test Fixtures

Synthetic JSON inventory fixtures for the Python CIDR overlap and subnet auditor demo.
All addresses use RFC 5737 documentation blocks (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`) and synthetic `.lab.internal` hostnames.

## JSON Schema

```json
{
  "inventory_name": "<string>",
  "generated_at": "<ISO-8601 UTC timestamp>",
  "subnets": [
    {
      "id": "<unique entry id>",
      "site": "<site name>",
      "vlan": "<integer VLAN ID>",
      "role": "<subnet role>",
      "cidr": "<IPv4 CIDR string>",
      "gateway": "<IPv4 gateway address>",
      "device": "<synthetic hostname>"
    }
  ]
}
```

## Fixture Expectations

### `inventory_clean.json` (9 entries)
- All 9 entries use valid, canonical (`strict=True`) RFC 5737 CIDRs across `dc-east`, `dc-west`, and `branch-north`.
- **Expected audit result**:
  - `0` invalid CIDRs
  - `0` host-bits-set CIDRs
  - `0` overlapping CIDR pairs
  - `0` duplicate `(site, vlan)` or duplicate CIDR entries
  - Clean exit status (`0`).

### `inventory_risky.json` (10 entries)
Contains intentional NetOps defects and `ipaddress` edge cases:
1. **Nested CIDR overlap**: `rsk-001` (`192.0.2.0/24`) contains `rsk-002` (`192.0.2.64/26`).
2. **Duplicate CIDR & duplicate `(site, vlan)`**: `rsk-003` and `rsk-004` both declare `203.0.113.0/26` on `branch-north` VLAN `210` (also an overlapping pair).
3. **Host-bits-set CIDR (`strict=True` vs `strict=False`)**: `rsk-005` (`198.51.100.5/25`) has host bits set; fails `ip_network(..., strict=True)`. When normalized with `strict=False` to `198.51.100.0/25`, it also overlaps `rsk-006` (`198.51.100.64/26`).
4. **Malformed CIDR string**: `rsk-007` (`192.0.2.999/24`) has an out-of-range octet and raises `ValueError` even with `strict=False`; the auditor must report it rather than crash.
5. **`/32` host-route overlap**: `rsk-009` (`203.0.113.140/32`) falls inside `rsk-008` (`203.0.113.128/26`).
6. **Control entry**: `rsk-010` (`203.0.113.192/28`) is clean and non-overlapping.

- **Expected audit result**:
  - Non-zero exit status (or structured failure report) without crashing.
  - Reports invalid CIDR (`rsk-007`), host-bits-set CIDR (`rsk-005`), duplicate VLAN/CIDR (`rsk-003`/`rsk-004`), and overlapping pairs (`rsk-001`/`rsk-002`, `rsk-003`/`rsk-004`, `rsk-008`/`rsk-009`, plus `rsk-005`/`rsk-006` when normalized).
