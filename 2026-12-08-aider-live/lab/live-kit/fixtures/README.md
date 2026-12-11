# Synthetic Router Configuration Fixtures

Cisco IOS-style intended vs. running configuration pairs for testing the config-drift checker.

- All addresses are strictly within RFC 5737 documentation ranges (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`).
- All BGP ASNs are RFC 6996 private ASNs (`65001`, `65002`, `65003`).
- No credentials, secrets, or real hostnames are included.
- Lines starting with `!` are IOS comments and should be ignored by the parser.

## Fixture Pairs

### 1. `rtr-edge-01` (Drifted)
- Intended: `rtr-edge-01.intended.cfg`
- Running: `rtr-edge-01.running.cfg`
- Expected drift items (7 atomic differences across 5 categories):
  1. **NTP server missing**: `192.0.2.11` (present in intended, missing in running)
  2. **NTP server extra**: `192.0.2.99` (absent in intended, present in running)
  3. **Logging host missing**: `192.0.2.20` (present in intended, missing in running)
  4. **Interface IP address changed** (`GigabitEthernet0/0`): intended `198.51.100.1 255.255.255.252`, running `198.51.100.5 255.255.255.252`
  5. **Interface admin state changed** (`GigabitEthernet0/1`): intended `no shutdown`, running `shutdown`
  6. **Static route missing**: `203.0.113.128 255.255.255.128 203.0.113.2`
  7. **Static route extra**: `192.0.2.128 255.255.255.128 198.51.100.2`
- Expected in-sync items (must NOT be reported as drift):
  - `hostname rtr-edge-01`
  - `ntp server 192.0.2.10`
  - `interface Loopback0` (`192.0.2.1 255.255.255.255`, `no shutdown`)
  - `router bgp 65001` and both neighbors (`198.51.100.2`, `203.0.113.2`)
  - `ip route 198.51.100.128 255.255.255.128 198.51.100.2`

### 2. `rtr-core-02` (Clean / Zero Drift)
- Intended: `rtr-core-02.intended.cfg`
- Running: `rtr-core-02.running.cfg`
- Expected drift items: **0** (comment header line differs only in `! Synthetic intended...` vs `! Synthetic running...`, which must be ignored).
