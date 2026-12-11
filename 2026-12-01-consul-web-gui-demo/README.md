# HashiCorp Consul Web GUI Hands-On Lab (Loopback-Only Ubuntu 24.04 LTS VM)

This lab installs official **HashiCorp Consul** (`v2.1.1`) from the official HashiCorp Linux APT repository inside an isolated **Ubuntu 24.04 LTS** virtual machine, binds all HTTP, DNS, gRPC, and cluster ports strictly to loopback (`127.0.0.1`), enables gossip encryption and default-deny ACLs, configures a least-privilege `dns-read` policy for the Consul DNS interface (`127.0.0.1:8600`), and enables the official Consul Web UI (`http://127.0.0.1:8500/ui/`).

> **Safety Warning:** This is a local isolated lab. Per the official [Secure Consul](https://developer.hashicorp.com/consul/docs/secure) documentation, Consul is not secure by default. Never expose an unhardened Consul HTTP listener or DNS port to a LAN or public network, and never run development agent mode (`-dev`) on a shared network.

## Requirements

- An isolated Ubuntu 24.04 LTS VM (e.g., Hyper-V Generation 2 or VMware; not Docker Desktop on Windows and not WSL2)
- Outbound HTTPS access to `apt.releases.hashicorp.com` and Ubuntu package mirrors
- `sudo` privileges inside the Ubuntu guest

## Files in This Lab

| File | Purpose |
| --- | --- |
| `install.sh` | Installs prerequisites, adds the official HashiCorp GPG key and APT repo, installs `consul`, writes loopback-only `/etc/consul.d/consul.hcl` + mode-600 `gossip.hcl`, adds the `Type=simple` systemd drop-in, starts `consul.service`, and bootstraps ACLs into a mode-600 `.env` file without printing secrets. |
| `verify.sh` | Checks `consul version`, `systemctl is-active consul`, `ss -tulpn` loopback-only sockets, Raft leader & `consul members`, catalog services, Consul DNS A/SRV lookups on `127.0.0.1:8600`, and HTTP 200 on `http://127.0.0.1:8500/ui/`. |
| `cleanup.sh` | Non-destructive cleanup: stops `lab-web-demo.service` (if present) and `consul.service` while leaving all configs, data, and the VM intact. |
| `sample.env` | Redacted environment template showing expected variable names (never commit a real `.env`). |
| `.gitignore` | Excludes `.env`, keys, tokens, VM folders, and `.vhdx`/`.img`/`.iso` artifacts. |

## Quick Start (Inside the Isolated Ubuntu 24.04 VM)

```bash
chmod +x install.sh verify.sh cleanup.sh
./install.sh
./verify.sh
```

To open the official Consul Web UI from your host browser without ever binding Consul to `0.0.0.0`, use a temporary loopback SSH port forward:

```bash
ssh -N -L 127.0.0.1:8500:127.0.0.1:8500 labadmin@<VM_IP>
```

Then open `http://127.0.0.1:8500/ui/` in your browser and sign in with the `CONSUL_HTTP_TOKEN` stored in your mode-600 `.env` file.

## Observed Versions & Results

- **Guest OS:** Ubuntu 24.04.5 LTS (`6.8.0-147-generic`)
- **Consul Version:** `Consul v2.1.1` (Revision `294ca169`, Build Date `2026-11-30T11:31:51Z`, Protocol `2`)
- **Loopback Listeners (`ss -tulpn`):** `127.0.0.1:8300` (TCP RPC), `127.0.0.1:8301` (TCP/UDP Serf LAN), `127.0.0.1:8302` (TCP/UDP Serf WAN), `127.0.0.1:8500` (TCP HTTP API & Web UI), `127.0.0.1:8503` (TCP gRPC TLS), `127.0.0.1:8600` (TCP/UDP DNS). Zero `0.0.0.0` listeners.
- **Consul DNS (`127.0.0.1:8600`):** Blocked by default-deny ACLs until a least-privilege `dns-read` policy (`node_prefix "" { policy = "read" } service_prefix "" { policy = "read" }`) is attached to the `anonymous` token; afterwards `consul.service.consul` resolves to `127.0.0.1` and SRV `1 1 8300 consul-lab-01.node.dc1.consul.`.
- **Sample Lab Services:** `edge-web-lab` (`127.0.0.1:18080`, live HTTP health check) and `netops-api-lab` (`192.0.2.10:8443`, RFC 5737 documentation address).

## Known Issues & Fixes Observed

1. **Permission denied reading `/etc/consul.d/consul.hcl`:** Because `consul.hcl` is locked to `0640` (`consul:consul`), use `sudo cat /etc/consul.d/consul.hcl`.
2. **`consul acl bootstrap` refused on `[::1]:8500`:** Ubuntu 24.04 resolves `localhost` to IPv6 `::1` first while Consul is bound strictly to IPv4 `127.0.0.1`. Export `CONSUL_HTTP_ADDR=http://127.0.0.1:8500` before running CLI commands.
3. **`systemctl start consul` 90-second timeout:** Consul v2.1.1 ships with `Type=notify` in `consul.service`. With `acl { default_policy = "deny" }` on a fresh single-node server, initial node sync is blocked until ACL bootstrap completes. Adding `/etc/systemd/system/consul.service.d/override.conf` with `[Service]\nType=simple` resolves the startup and restart timeout cleanly.

## Non-Destructive Cleanup

```bash
./cleanup.sh
```

Then stop the VM cleanly on your host hypervisor (do not delete the VM or its disks if you plan to reuse the lab).

## Official HashiCorp Consul Sources

- [Install Consul](https://developer.hashicorp.com/consul/install)
- [How to install Consul](https://developer.hashicorp.com/consul/docs/fundamentals/install)
- [Consul agents configuration file reference](https://developer.hashicorp.com/consul/docs/reference/agent/configuration-file)
- [Consul DNS overview](https://developer.hashicorp.com/consul/docs/discover/dns)
- [Secure Consul](https://developer.hashicorp.com/consul/docs/secure)
- [Commands: Agent](https://developer.hashicorp.com/consul/commands/agent)
