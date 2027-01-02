# NETCONF Automation with Python ncclient — Configure Cisco IOS XE Without the CLI

Live GNS3 lab demonstrating RFC 6241 NETCONF automation with Python `ncclient 0.8.0` against a live **Cisco Catalyst 8000V 17.18.02** (`IOSXE-RTR01`) router — from enabling `netconf-yang` and `candidate-datastore` live on the router through `<hello>` capabilities, full and subtree-filtered `<get-config>`, transactional `<edit-config>` + `<validate>` + `<commit>` + `<save-config>`, two-way verification (NETCONF XML readback + router CLI), YANG schema validation rejection (`<rpc-error>` + `<discard-changes>`), and deliberate rollback/restore.

## Topology

```
+-----------------------------------+          +--------------------+          +------------------------------------------+
| Auto-Host (Debian 12 / Python 3.11|   eth0   |    Mgmt-Switch     |   Gi1    | IOSXE-RTR01 (Cisco Catalyst 8000V 17.18) |
| ncclient 0.8.0 / lxml 6.2.1)      +----------+  10.190.0.0/24     +----------+  Gi1: 10.190.0.11/24 (NETCONF TCP 830)  |
| eth0: 10.190.0.10/24              |          +--------------------+          |  Gi2: 10.190.20.1/24 (Uplink)           |
| eth1: NAT-Cloud (Internet)        |                                          |  Lo100: 10.100.100.1/32 (via NETCONF)   |
+-----------------------------------+                                          +------------------------------------------+
```

## Included Files

- `gns3/ncclient-netconf-iosxe-lab.gns3project` — Topology-only GNS3 export (zero node disk images embedded)
- `gns3/topology.json` — Node and port mapping
- `scripts/build_gns3_lab.py` — Builds and starts the GNS3 lab topology via the GNS3 REST API
- `scripts/setup_lab.sh` — Steps to replicate the lab environment and router baseline
- `scripts/run_demo_steps.sh` — Runs every NETCONF demonstration step live in order
- `scripts/01_hello_capabilities.py` — Connects over SSH port 830 and inspects `<hello>` server capabilities
- `scripts/02_get_config_full.py` — Pulls the full `running` datastore as XML
- `scripts/03_get_config_filter.py` — Pulls ONLY `<interface/>` using a NETCONF XML subtree filter
- `scripts/04_edit_config_commit.py` — Locks `candidate`, pushes `Loopback100` + `Gi2` description + static route, validates, commits, and saves
- `scripts/05_verify_readback.py` — Verifies the committed changes via filtered `<get-config>`
- `scripts/06_validate_error_and_rollback.py` — Demonstrates YANG validation rejection (`999.0.0.1`) and transactional rollback (`nc:operation="delete"`)
- `scripts/verify.py` — Automated 5-check verification suite
- `configs/iosxe-rtr01-running.cfg` — Final verified running configuration captured from `IOSXE-RTR01`

## Quick Start

1. Import `gns3/ncclient-netconf-iosxe-lab.gns3project` into GNS3 (or run `python3 scripts/build_gns3_lab.py`).
2. Follow `scripts/setup_lab.sh` to verify management connectivity (`10.190.0.10` <-> `10.190.0.11`) and enable `netconf-yang` + `netconf-yang feature candidate-datastore`.
3. Run `bash scripts/run_demo_steps.sh` from `Auto-Host` and validate with `python3 scripts/verify.py`.
