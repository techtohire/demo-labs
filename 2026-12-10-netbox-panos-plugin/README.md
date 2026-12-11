# Managing Palo Alto PAN-OS 11.0.2 Firewalls via NetBox 4.7.7 PAN-OS Plugins

This folder contains the reproducible lab files from the live Network Technician demonstration managing a 3-zone Palo Alto Networks PA-VM 11.0.2 firewall (`fw-edge-01`) inside GNS3 using **NetBox 4.7.7** with two active open-source plugins:

- **NetBox Panorama ConfigPump Plugin (`v1.3.1`):** https://github.com/rautanen-io/netbox-panorama-configpump-plugin
- **NetBox Security Plugin (`>=1.6.0`):** https://github.com/andy-shady-org/netbox-security

> **Lab-Only Notice:** All addresses in this repository belong to RFC 5737 documentation ranges (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`) inside an isolated local GNS3 lab VM. No Palo Alto appliance images, credentials, or upstream clones are included.

## Repository Contents

- `docker/Dockerfile` — Extends `netboxcommunity/netbox:v4.7.7`, installs `netbox-panorama-configpump-plugin==1.3.1` and `netbox-security>=1.6.0`, applies the standalone PA-VM compatibility helper, and runs `collectstatic`.
- `docker/configuration/plugins.py` — Enables both plugins and binds the ConfigPump token alias (`FW_EDGE_01_TOKEN`) to the runtime `PANOS_API_KEY` environment variable.
- `docker/patch_standalone_panos.py` — Two minimal standalone PA-VM NGFW adjustments: `<vsys>vsys1</vsys>` lock-query fallback (while preserving Panorama syntax first) and ephemeral PAN-OS rule `uuid` attribute normalization during XML diffing.
- `docker/docker-compose.yml` — Runs PostgreSQL 16, Valkey 8, NetBox 4.7.7 (`127.0.0.1:8088`), and NetBox RQ Worker.
- `scripts/seed_netbox_panos.py` — Seeds `fw-edge-01` DCIM/IPAM, NetBox Security Zones/Addresses/AddressSets/Applications/ApplicationSets/ZonePolicies, the `panos-vsys1-xml` Jinja2 `ConfigTemplate`, and ConfigPump Connection + 5 standalone `vsys1` `manual_xpath_entries`.
- `scripts/sync_security_to_context.py` — Compiles live `netbox_security` models into `fw-edge-01`'s `ConfigContext` and validates rendered PAN-OS XML.
- `scripts/configpump_cli.py` — CLI driver for `status`, `show-template`, `sync-context`, `show-diff`, `pull`, `push`, `inject-pending`, and `revert-pending`.
- `scripts/seed_brownfield_v2.py`, `scripts/panos_commit.py`, `scripts/test_dataplane.py` — Brownfield baseline reset, PAN-OS XML API policy-match / drift helper, and 3-zone GNS3 dataplane traffic verifier.

## Quick Start (Isolated Lab VM)

1. Export your lab firewall API key in the shell (`export PANOS_API_KEY="..."`, never committed to Git).
2. Build and launch NetBox 4.7.7 + plugins:
   ```bash
   cd docker
   docker compose up -d --build
   ```
3. Seed NetBox DCIM, NetBox Security, and ConfigPump objects:
   ```bash
   docker compose exec -T netbox /opt/netbox/venv/bin/python /opt/netbox/netbox/manage.py shell < ../scripts/seed_netbox_panos.py
   ```
4. Compile NetBox Security -> ConfigContext, pull live XML, review the Monaco side-by-side diff in NetBox (`/dcim/devices/1/panorama-diff/`), and execute the lock-guarded push:
   ```bash
   python3 ../scripts/configpump_cli.py sync-context
   python3 ../scripts/configpump_cli.py pull
   python3 ../scripts/configpump_cli.py push
   ```
