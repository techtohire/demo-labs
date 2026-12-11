# Infrahub + GNS3 Cisco Campus Live Lab (2026-12-09-infrahub-gns3-cisco)

Hands-on NetDevOps lab demonstrating [Opsmill Infrahub](https://github.com/opsmill/infrahub) (`1.12.5`) managing a **live 4-node Cisco router and Layer 2/3 switch campus topology** in GNS3 (`2.2.63`) on Ubuntu 24.04 — from custom YAML schemas and baseline Netmiko SSH deployment with live eBGP, through Git-style branching, database uniqueness constraints, Proposed Changes, branch dry-runs, atomic merges, and closed-loop config drift detection and auto-remediation.

> **Lab-Only Notice:** Every router, switch, bridge, and container runs strictly locally inside an isolated Ubuntu 24.04 lab VM using RFC 5737 documentation IP blocks (`192.0.2.0/24` out-of-band management, `198.51.100.0/30` transit links, `203.0.113.0/24` BGP loopbacks). No licensed Cisco images are included in this repository; bring your own licensed GNS3 router and switch images.

## Upstream Projects

- Infrahub: https://github.com/opsmill/infrahub
- Infrahub Official Docker Compose: https://infrahub.opsmill.io
- Infrahub Docs: https://docs.infrahub.app
- GNS3: https://github.com/GNS3/gns3-server

## Versions Tested

| Component | Version |
|---|---|
| Infrahub (`registry.opsmill.io/opsmill/infrahub`) | `1.12.5` |
| Neo4j / PostgreSQL / RabbitMQ / Redis | `2026.05.0` / `18-alpine` / `4.2.1` / `8.4.0` |
| GNS3 Server & GUI | `2.2.63` (KVM hardware acceleration) |
| `infrahub-sdk[ctl]` (`infrahubctl`) | `1.24.0` |
| `netmiko` / `paramiko` | `4.8.0` / `3.x` (`paramiko<4` pinned for IOS 15.9 KEX) |
| Python | `3.12.3` |

## Topology

- **`Mgmt-Cloud` (`br-labmgmt` `192.0.2.1/24`)** → **`mgmt-sw`** → `Gi0/0` out-of-band management on all 4 Cisco devices:
  - `core-rtr-01` (`192.0.2.11`, ASN `65100`, Loopback0 `203.0.113.1/32`)
  - `core-rtr-02` (`192.0.2.12`, ASN `65200`, Loopback0 `203.0.113.2/32`)
  - `dist-sw-01` (`192.0.2.21`, VLANs `100 CORP_DATA`, `200 VOICE_LAB`, later `300 NETOPS_MGMT`)
  - `access-sw-01` (`192.0.2.22`, 802.1Q trunk to `dist-sw-01`, access ports on `Gi0/2` & `Gi0/3`)
- **Data plane:** `core-rtr-01 Gi0/1` ↔ `core-rtr-02 Gi0/1` (`198.51.100.0/30` eBGP), dual L3 downlinks to `dist-sw-01`, and `dist-sw-01 Gi0/3` ↔ `access-sw-01 Gi0/1` (802.1Q trunk).

## Quick Start

```bash
# 1. Start GNS3 local server and build/bootstrap the 4-node Cisco campus
gns3server --local --host 127.0.0.1 --port 3080 &
python3 lab/scripts/gns3_build_topology.py

# 2. Start official Infrahub 1.12.5 Docker Compose stack
curl -fsSL https://infrahub.opsmill.io -o docker-compose.yml
docker compose -p infrahub up -d

# 3. Install infrahubctl, Netmiko, and paramiko<4 (for Cisco IOS 15.9 SSH KEX)
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python 'infrahub-sdk[ctl]' netmiko 'paramiko<4'
source .venv/bin/activate
export INFRAHUB_ADDRESS="http://127.0.0.1:8000" INFRAHUB_USERNAME="admin" INFRAHUB_PASSWORD="infrahub"

# 4. Load custom 5-object Cisco schema, seed live GNS3 devices, and push baseline via SSH
infrahubctl schema load lab/schemas/cisco_netops.yml
python lab/scripts/seed_cisco_sot.py
python lab/scripts/sync_to_cisco.py --branch main --apply --verify

# 5. Git-style branch -> duplicate VLAN constraint test -> dry-run -> merge -> deploy
infrahubctl branch create add-vlan300-and-bgp
python lab/scripts/branch_cisco_change.py --branch add-vlan300-and-bgp --duplicate-vlan-test
python lab/scripts/branch_cisco_change.py --branch add-vlan300-and-bgp
python lab/scripts/create_proposed_change.py --source add-vlan300-and-bgp --name "Deploy VLAN 300 and Loopback10 BGP prefix"
python lab/scripts/sync_to_cisco.py --branch add-vlan300-and-bgp --device dist-sw-01
infrahubctl branch validate add-vlan300-and-bgp
infrahubctl branch merge add-vlan300-and-bgp
python lab/scripts/sync_to_cisco.py --branch main --apply --verify

# 6. Closed-loop config drift demo (inject -> audit -> auto-remediate -> verify)
python lab/scripts/drift_demo.py --inject
python lab/scripts/drift_demo.py --branch main
python lab/scripts/drift_demo.py --branch main --remediate
python lab/scripts/drift_demo.py --branch main
```

## Observed Results

- **Live eBGP Convergence:** Pushing Infrahub `main` established live eBGP between `core-rtr-01` (AS 65100) and `core-rtr-02` (AS 65200); after merging `add-vlan300-and-bgp` and re-syncing, `core-rtr-02` learned both `203.0.113.1/32` and `203.0.113.10/32` (`State/PfxRcd: 2`) while both switches activated `VLAN 300 NETOPS_MGMT`.
- **Constraint Enforcement:** Attempting to add duplicate `vlan_id: 100` failed immediately in Infrahub with `UNIQUENESS_VIOLATION` before generating or pushing any router/switch commands.
- **Drift Detection & Remediation:** Injecting rogue `VLAN 666 (ROGUE_TEMP)` + `TEMP_MANUAL_HACK` on `dist-sw-01` and `UNAPPROVED_HOTFIX` on `core-rtr-01` triggered 3 exact deviations; `--remediate` removed rogue VLAN 666, restored approved descriptions, and returned all 4 Cisco devices to `0` drift items.
- **Operational Note:** Pin `paramiko<4` when automating older Cisco IOS 15.9 images over SSH, as Paramiko 5 removed `diffie-hellman-group14-sha1` from default KEX negotiation.

## Files Included

- `lab/schemas/cisco_netops.yml` — 5-object Cisco schema (`CiscoSite`, `CiscoDevice`, `CiscoInterface`, `CiscoVlan`, `CiscoBgpSession`)
- `lab/scripts/gns3_build_topology.py` — GNS3 v2 API topology builder & console SSHv2 bootstrapper (uses your own local GNS3 router/switch images)
- `lab/scripts/seed_cisco_sot.py` — seeds the 4 live Cisco devices, VLANs, interfaces, and eBGP peerings
- `lab/scripts/sync_to_cisco.py` — branch-aware GraphQL → Cisco IOS generator + Netmiko SSH dry-run/apply/verify runner
- `lab/scripts/branch_cisco_change.py` — duplicate-VLAN constraint failure test + VLAN 300 / Loopback10 staging
- `lab/scripts/create_proposed_change.py` — opens a `CoreProposedChange` for peer review
- `lab/scripts/drift_demo.py` — rogue VLAN / description drift injector, live audit against Infrahub `main`, and auto-remediator
