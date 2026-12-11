# Comprehensive Masterclass: Managing Palo Alto PAN-OS 11.0.2 via NetBox 4.7.7 PAN-OS Plugins

This folder contains all reproducible lab files from the 44-minute comprehensive Network Technician live masterclass managing a 3-zone Palo Alto Networks PA-VM 11.0.2 firewall (`fw-edge-01`) inside GNS3 using **NetBox 4.7.7** with two active open-source plugins and a native NetBox Custom Script:

- **NetBox Panorama ConfigPump Plugin (`v1.3.1`):** https://github.com/rautanen-io/netbox-panorama-configpump-plugin
- **NetBox Security Plugin (`>=1.6.0`):** https://github.com/andy-shady-org/netbox-security

> **Lab-Only Notice:** All addresses in this repository belong to RFC 5737 documentation ranges (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`) inside an isolated local GNS3 lab VM. No Palo Alto appliance images, credentials, or upstream clones are included.

## Repository Contents

- `docker/Dockerfile` — Extends `netboxcommunity/netbox:v4.7.7`, installs `netbox-panorama-configpump-plugin==1.3.1` and `netbox-security>=1.6.0`, applies the standalone PA-VM compatibility helper, copies `plugins.py` and the Custom Script, and runs `collectstatic`.
- `docker/configuration/plugins.py` — Enables both plugins and binds the ConfigPump token alias (`FW_EDGE_01_TOKEN`) to the runtime `PANOS_API_KEY` environment variable.
- `docker/patch_standalone_panos.py` — Minimal standalone PA-VM NGFW compatibility helper: `<vsys>vsys1</vsys>` lock-query fallback (preserving Panorama syntax first) and ephemeral PAN-OS rule `uuid` attribute normalization during XML diffing.
- `docker/docker-compose.yml` — Runs PostgreSQL 16, Valkey 8, NetBox 4.7.7 (`127.0.0.1:8088`), and NetBox RQ Worker with environment-injected secrets (`PANOS_API_KEY`, `NETBOX_ADMIN_PASSWORD`).
- `docker/scripts/sync_panos_security.py` — Native NetBox Custom Script (`Customization -> Scripts -> Sync NetBox Security to PAN-OS Context`) allowing 1-click compilation of live `netbox-security` objects into `ConfigContext` and ConfigPump diff updates straight from the NetBox Web GUI.
- `scripts/seed_netbox_panos.py` — Seeds `fw-edge-01` DCIM/IPAM, NetBox Security Zones/Addresses/AddressSets/Applications/ApplicationSets/ZonePolicies, the `panos-vsys1-xml` Jinja2 `ConfigTemplate`, and ConfigPump Connection + 5 standalone `vsys1` `manual_xpath_entries`.
- `scripts/probe_panos_locks.py` — Live PAN-OS XML API probe demonstrating Panorama vs standalone PA-VM lock-query responses.
- `scripts/configpump_cli.py` — CLI helper for `status`, `show-template`, `sync-context`, `show-diff`, `pull`, `push`, `inject-pending`, and `revert-pending`.
- `scripts/seed_brownfield_v2.py`, `scripts/panos_commit.py`, `scripts/show_interfaces.py`, `scripts/test_dataplane_full.py` — Brownfield baseline reset, PAN-OS XML API policy-match/drift helper, interface check, and 7-flow 3-zone GNS3 dataplane traffic verifier (covering both Day-1 and Day-2 port 8080 checks).

## Quick Start (Isolated Lab VM)

1. Export secrets in your shell (never committed to Git):
   ```bash
   export PANOS_API_KEY="<your-lab-panos-api-key>"
   export NETBOX_ADMIN_PASSWORD="<your-lab-netbox-password>"
   ```
2. Build and launch NetBox 4.7.7 + plugins:
   ```bash
   cd docker
   docker compose build netbox
   docker compose up -d
   ```
3. Seed NetBox DCIM, IPAM, NetBox Security, and ConfigPump objects:
   ```bash
   docker compose exec -T netbox /opt/netbox/venv/bin/python /opt/netbox/netbox/manage.py shell < ../scripts/seed_netbox_panos.py
   ```
4. Open NetBox at `http://127.0.0.1:8088/`, run **Customization -> Scripts -> Sync NetBox Security to PAN-OS Context**, review **fw-edge-01 -> Render Config** and **Panorama Config Diff**, and trigger **Pull** / **Push** directly from **Panorama ConfigPump -> Connections -> edge-firewall-sync**.
