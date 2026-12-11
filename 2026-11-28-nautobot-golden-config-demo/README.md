# Nautobot Golden Config Demo Lab (Backup, Intended, Compliance & Remediation)

A complete, self-contained local lab for practicing the **Nautobot Golden Configuration** app (`nautobot-golden-config` 3.1.0) on **Nautobot 3.2** with **Nornir** (`nautobot-plugin-nornir` 3.4.0), **HierConfig**, local HTTP Git repositories, and two live **FRRouting (FRR) 10.3.1** routers running in **containerlab**.

## Cost Note

**Free** — runs entirely on local Docker Engine and containerlab resources inside your own Linux host or VM. All container images (`ghcr.io/nautobot/nautobot:3.2-py3.12`, `quay.io/frrouting/frr:10.3.1`, `postgres:16-alpine`, `redis:7-alpine`, `alpine:3.21`) and Python packages are public and open source.

## Addressing (RFC 5737)

All IP addresses in this lab use RFC 5737 documentation ranges:

| Component | IPv4 Address | Purpose |
|---|---|---|
| `gc-lab-postgres` | `198.51.100.2` | PostgreSQL 16 database |
| `gc-lab-redis` | `198.51.100.3` | Redis 7 broker and cache |
| `gc-lab-git` | `198.51.100.4` | Local HTTP Git server (`gc-backups`, `gc-intended`, `gc-jinja-templates`) |
| `gc-lab-nautobot` | `198.51.100.5` | Nautobot 3.2 Web GUI (published on `:8080`) |
| `gc-lab-worker` | `198.51.100.6` | Celery worker executing Golden Config & Nornir jobs |
| `gc-lab-beat` | `198.51.100.7` | Celery beat scheduler |
| `rtr-edge-01` | `198.51.100.11` (Lo0 `192.0.2.1/32`) | Managed FRR 10.3.1 router (containerlab) |
| `rtr-edge-02` | `198.51.100.12` (Lo0 `192.0.2.2/32`) | Managed FRR 10.3.1 router (containerlab) |

## Prerequisites

- Ubuntu 24.04 (or any Linux host/VM) with at least 8 GB RAM and 20 GB free disk
- Docker Engine + Docker Compose plugin
- [containerlab](https://containerlab.dev/) (`0.54+` / tested on `0.83.0`)

## Quick Start

1. **Copy the example environment file:**
   ```bash
   cp .env.example .env
   ```

2. **Build the FRR + SSH router image:**
   ```bash
   docker build -t gc-lab-frr-ssh:10.3.1 ./frr-ssh
   ```

3. **Build and start the Nautobot Golden Config stack:**
   ```bash
   docker compose up -d --build
   ```
   Wait for initial database migrations to finish (typically 3–5 minutes on first boot):
   ```bash
   until curl -sf http://127.0.0.1:8080/login/ >/dev/null; do sleep 5; done
   echo "Nautobot is ready!"
   ```

4. **Deploy the two FRR routers with containerlab:**
   ```bash
   sudo containerlab deploy -t clab/topology.clab.yml
   ```

5. **Bootstrap devices, Git repositories, GraphQL SoT query, Compliance Rules, and Remediation Settings:**
   ```bash
   docker cp bootstrap_nautobot.py gc-lab-nautobot:/tmp/bootstrap_nautobot.py
   docker exec gc-lab-nautobot python3 /tmp/bootstrap_nautobot.py
   docker compose restart celery_worker celery_beat
   ```

6. **Open the Nautobot Web GUI:**
   - Navigate to `http://<lab-vm-ip>:8080`
   - Sign in with the dummy lab credentials configured in `.env` (`admin` / `LabAdmin2026!`)
   - Sync the three Git repositories under **Extensibility -> Git Repositories**
   - Run **Backup Configurations**, **Intended Configurations**, and **Perform Configuration Compliance** under **Golden Config -> Configuration Compliance** or **Jobs**

## Simulating Drift & Running Remediation

1. Inject deliberate configuration drift on `rtr-edge-01`:
   ```bash
   docker exec clab-gc-lab-routers-rtr-edge-01 vtysh \
     -c "configure terminal" \
     -c "no log syslog informational" \
     -c "ip route 203.0.113.128/25 Null0" \
     -c "end"
   ```
2. Re-run **Backup Configurations** and **Perform Configuration Compliance** in the Nautobot GUI.
3. Open **Golden Config -> Configuration Compliance** to inspect the failing `logging` (missing line) and `static_routes` (extra line) diffs.
4. Generate a **Config Plan** from Remediation under **Golden Config -> Config Plans**, approve it, and deploy it via Nornir.
5. Re-run **Backup Configurations** and **Perform Configuration Compliance** to verify 100% compliance is restored.

## Teardown / Cleanup

Destroy the containerlab routers and stop the Docker Compose stack (including volumes):

```bash
sudo containerlab destroy -t clab/topology.clab.yml --cleanup
docker compose down -v
```

## Official Documentation

- [Nautobot Golden Configuration Documentation](https://docs.nautobot.com/projects/golden-config/en/latest/)
- [Nautobot Documentation](https://docs.nautobot.com/projects/core/en/stable/)
- [Nautobot Plugin Nornir Documentation](https://docs.nautobot.com/projects/plugin-nornir/en/latest/)
- [HierConfig Documentation](https://hier-config.readthedocs.io/)
