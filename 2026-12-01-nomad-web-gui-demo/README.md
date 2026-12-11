# HashiCorp Nomad Web GUI Hands-On Lab (Isolated Ubuntu 24.04 LTS VM)

This lab installs official **HashiCorp Nomad** from the official HashiCorp Linux APT repository inside an isolated Ubuntu 24.04 LTS virtual machine, binds all Nomad listeners strictly to loopback (`127.0.0.1`), enables the official Nomad Web UI and ACLs, and runs sample service and batch jobs.

> **Safety & Cost Warning:** This is a local isolated lab. Never expose an unhardened Nomad listener to a LAN or public network, and never use a development agent mode (`nomad agent -dev`) on a shared network.

## Prerequisites

- An isolated Ubuntu 24.04 LTS virtual machine (Hyper-V Gen 2 or VMware; not Docker Desktop on Windows and not WSL2).
- SSH access from your workstation to the VM so you can forward `127.0.0.1:4646` locally without ever binding Nomad to a non-loopback address.
- Outbound HTTPS access from the VM to `apt.releases.hashicorp.com` during installation.

## Files in This Folder

- `nomad.hcl` — Single-node server + client configuration bound strictly to `127.0.0.1` with `ui { enabled = true }` and `acl { enabled = true }`.
- `install.sh` — Installs official `nomad` from the HashiCorp APT repository, writes `/etc/nomad.d/nomad.hcl`, starts `nomad.service`, and bootstraps the ACL management token into a mode-600 file (`~/.nomad-lab.env`).
- `verify.sh` — Verifies `nomad version`, `systemd` service status, loopback-only listening sockets (`127.0.0.1:4646`), HTTP 200 on `/ui/`, server members, node status, and job status.
- `cleanup.sh` — Non-destructive cleanup: stops demo jobs and `nomad.service` while leaving the VM and disks intact.
- `sample.env` — Redacted environment template (copy to `~/.nomad-lab.env` with `chmod 600`; never commit real tokens).
- `jobs/net-probe-service.nomad.hcl` — Sample 2-instance service job using RFC 5737 addresses (`192.0.2.10`, `198.51.100.20`, `203.0.113.30`) on loopback.
- `jobs/config-audit-batch.nomad.hcl` — Sample batch job that validates RFC 5737 sample inventory entries and exits cleanly.

## Quick Start (Inside the Ubuntu 24.04 LTS VM)

```bash
chmod +x install.sh verify.sh cleanup.sh
./install.sh
```

Access the Nomad Web UI from your workstation over a loopback-only SSH tunnel:

```bash
ssh -N -L 127.0.0.1:4646:127.0.0.1:4646 ubuntu@<VM_IP>
```

Then open `http://127.0.0.1:4646/ui/` in your browser and sign in with the management token stored in `~/.nomad-lab.env` (never paste or print the token in shared terminals or screenshots).

## Run Sample Jobs & Verify

```bash
set -a && source ~/.nomad-lab.env && set +a
nomad job run jobs/net-probe-service.nomad.hcl
nomad job run jobs/config-audit-batch.nomad.hcl
./verify.sh
```

## Non-Destructive Cleanup

```bash
./cleanup.sh
```

Then shut down or stop the VM cleanly from your hypervisor without deleting the VM or its virtual disks.

## Official HashiCorp Nomad Sources

- What is Nomad: https://developer.hashicorp.com/nomad/docs/what-is-nomad
- Documentation: https://developer.hashicorp.com/nomad/docs
- Install Nomad: https://developer.hashicorp.com/nomad/install
- Nomad Quickstart: https://developer.hashicorp.com/nomad/docs/quickstart
- Quick Start Tutorial: https://developer.hashicorp.com/nomad/tutorials/get-started
- Nomad Agent Configuration: https://developer.hashicorp.com/nomad/docs/configuration
- Networking: https://developer.hashicorp.com/nomad/docs/networking
- Nomad Job Specification: https://developer.hashicorp.com/nomad/docs/job-specification
- Secure Nomad: https://developer.hashicorp.com/nomad/docs/secure
- Architecture: https://developer.hashicorp.com/nomad/docs/architecture
- Nomad CLI Reference: https://developer.hashicorp.com/nomad/commands
- `nomad agent` Command: https://developer.hashicorp.com/nomad/commands/agent
