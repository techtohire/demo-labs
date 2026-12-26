# OpenConfig YANG Data Modeling, Deviations & Validation Practice Lab

Runnable OpenConfig-pattern YANG 1.1 models, vendor deviation module, RFC 7951 `JSON_IETF` intent payload, and a self-tested Python validator from the **Network Technician** OpenConfig Deep Dive.

## Contents
- `yang/openconfig-interface-demo.yang` — Illustrates OpenConfig's signature twin `config/` + `state/` (`config false`) containers reusing a shared `grouping`, typed `uint16` MTU range, and `list` key `leafref`.
- `yang/vendor-deviation-example.yang` — Real YANG `deviation` narrowing hardware MTU from `9216` to `9000`.
- `payloads/openconfig-spine1-intent.json` — RFC 7951 module-qualified `JSON_IETF` config for `openconfig-interfaces` + `openconfig-network-instance` (DEFAULT VRF + eBGP AS 65001 -> AS 65101).
- `validate_openconfig.py` — Offline validator testing YANG patterns, RFC 7951 compliance, vendor deviation catches, and read-only `state/` write protection (`--self-test`).

## Quick Local Practice
```bash
python3 validate_openconfig.py --self-test

# Optional (if pyang is installed): render ASCII YANG tree
pyang -f tree yang/openconfig-interface-demo.yang
```
