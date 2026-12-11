# HashiCorp Boundary Web GUI Hands-On Lab (Ubuntu 24.04 LTS)

Self-hosted **HashiCorp Boundary Community Edition (`0.21.3`)** deployed on an isolated Ubuntu 24.04 LTS virtual machine with all listeners bound strictly to `127.0.0.1` and Web UI access over a loopback SSH tunnel.

> **Cost and Safety Note:** This is a local isolated lab with zero cloud spend. All Boundary listeners (`9200`, `9201`, `9202`) and PostgreSQL (`5432`) bind exclusively to `127.0.0.1`. Do not expose Boundary to a public network in this lab configuration.

## What This Lab Covers

- Installing official self-hosted HashiCorp Boundary Community Edition (`0.21.3`) from the signed HashiCorp APT repository (`apt.releases.hashicorp.com`).
- Running local PostgreSQL on `127.0.0.1:5432` and storing generated lab credentials and AEAD KMS keys in mode-`600` files (`/etc/boundary.d/secrets.env`, `/etc/boundary.d/boundary.hcl`, `/etc/boundary.d/init.json`).
- Binding all three Boundary listeners strictly to loopback:
  - `127.0.0.1:9200` (`api` — Controller API and Web UI)
  - `127.0.0.1:9201` (`cluster` — Controller-to-Worker communication)
  - `127.0.0.1:9202` (`proxy` — Worker session proxy)
- Reaching the official Boundary Admin Console Web UI at `http://127.0.0.1:9200` via an SSH loopback tunnel.
- Exploring Global, Organization, and Project scopes, Users, Groups, Roles and Grants, Auth Methods, Workers, Aliases, Host Catalogs, Hosts, Host Sets, Credential Stores, Targets, and live Session creation/cancellation.

## Files in This Folder

| File | Purpose |
| --- | --- |
| `install.sh` | Installs official HashiCorp Boundary + PostgreSQL, writes loopback-only config, initializes the database, and starts `boundary.service`. |
| `boundary.hcl.example` | Redacted sample Boundary HCL configuration (no real keys or passwords). |
| `verify.sh` | Verifies the official binary/package version, active `systemd` service, loopback-only listeners (`127.0.0.1`), mode-`600` secret file permissions, and local HTTP 200 Web UI response. |
| `cleanup.sh` | Cleanly stops `boundary` and `postgresql` services without deleting VM disks or lab files. |
| `.gitignore` | Excludes secrets, keys, state files, `boundary.hcl`, `vm/`, and VM disk images. |

## Prerequisites

- An isolated Ubuntu 24.04 LTS virtual machine (e.g., Hyper-V Gen 2, 2 vCPUs, 4 GB RAM, 20 GB disk).
- SSH key access to the VM (`labadmin@<VM_IP>`).

## Quick Start

1. Copy the scripts to the Ubuntu 24.04 LTS VM and run the installer:

   ```bash
   chmod +x install.sh verify.sh cleanup.sh
   sudo ./install.sh
   ```

2. Verify loopback-only listeners and package version:

   ```bash
   sudo ./verify.sh
   ```

3. From your workstation, open a loopback SSH tunnel to reach the official Boundary Web UI:

   ```bash
   ssh -N -L 127.0.0.1:9200:127.0.0.1:9200 labadmin@<VM_IP>
   ```

4. Open `http://127.0.0.1:9200` in your browser and sign in using the initial `admin` login name and password stored in mode-`600` `/etc/boundary.d/init.json` on the VM.

5. Optional: test a live TCP session from the VM CLI so it appears as **Active** in the Web UI **Sessions** view, then cancel it from the Web UI:

   ```bash
   export BOUNDARY_ADDR=http://127.0.0.1:9200
   boundary authenticate password -auth-method-id <AUTH_METHOD_ID> -login-name admin
   boundary connect -target-id <TARGET_ID> -listen-addr 127.0.0.1
   ```

6. Stop services cleanly when finished:

   ```bash
   sudo ./cleanup.sh
   ```

   Then power off the virtual machine without deleting its disk files so you can resume practice later.

## Observed Configuration Note (AEAD KMS Keys)

While `controller.database.url` supports `env://BOUNDARY_PG_URL`, the `kms "aead"` stanza's `key` field expects the raw 32-byte base64 key string directly (passing `env://...` fails with `illegal base64 data at input byte 3`). In this lab, `install.sh` writes the generated base64 keys into `/etc/boundary.d/boundary.hcl` and restricts the file to `chmod 600` owned by `boundary:boundary`.

## Official HashiCorp Boundary Documentation

- [Boundary Documentation Home](https://developer.hashicorp.com/boundary/docs)
- [What is Boundary](https://developer.hashicorp.com/boundary/docs/what-is-boundary)
- [Install Boundary](https://developer.hashicorp.com/boundary/install)
- [Official Binary Releases](https://releases.hashicorp.com/boundary/)
- [Self-Managed Deploy](https://developer.hashicorp.com/boundary/docs/deploy/self-managed)
- [Controller Configuration](https://developer.hashicorp.com/boundary/docs/configuration/controller)
- [Workers](https://developer.hashicorp.com/boundary/docs/workers)
- [Listeners](https://developer.hashicorp.com/boundary/docs/monitor/listeners)
- [Domain Model](https://developer.hashicorp.com/boundary/docs/domain-model)
- [Users](https://developer.hashicorp.com/boundary/docs/domain-model/users)
- [Auth Methods](https://developer.hashicorp.com/boundary/docs/domain-model/auth-methods)
- [Roles](https://developer.hashicorp.com/boundary/docs/domain-model/roles)
- [Hosts](https://developer.hashicorp.com/boundary/docs/domain-model/hosts)
- [Host Catalogs](https://developer.hashicorp.com/boundary/docs/domain-model/host-catalogs)
- [Targets](https://developer.hashicorp.com/boundary/docs/domain-model/targets)
- [Sessions](https://developer.hashicorp.com/boundary/docs/domain-model/sessions)
- [Desktop Client](https://developer.hashicorp.com/boundary/docs/desktop)
- [Data Encryption](https://developer.hashicorp.com/boundary/docs/secure/encryption/data-encryption)
