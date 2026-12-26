# BGP RPKI Route Origin Validation (ROV), IRR Filtering & DDoS FlowSpec/RTBH Lab

Runnable FRRouting border configs, Routinator RPKI validator config, and a self-tested RFC 6811 ROV / FlowSpec simulator from the **Network Technician** Network Security deep dive.

## Contents
- `frr/border-rpki-flowspec.conf` — Production FRRouting border BGP config with dual RPKI RTR caches (`TCP/3323`), strict bogon & `/25+` filters, `match rpki invalid` drop, `valid` LP 120 preference, `maximum-prefix` protection, `65535:666` RTBH blackhole community, and RFC 8955 `ipv4 flowspec`.
- `routinator/routinator.conf` — NLnet Labs Routinator RPKI Relying Party TOML configuration.
- `rpki_rov_validator.py` — Self-tested Python RFC 6811 ROV, bogon, maxLength hijack, and FlowSpec policy validator (`--self-test`).

## Quick Local Practice
```bash
python3 rpki_rov_validator.py --self-test
```
