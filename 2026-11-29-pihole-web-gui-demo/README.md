# Pi-hole Admin Web GUI — Disposable Docker Practice Lab

Hands-on disposable Docker lab for the **Network Technician** Pi-hole Admin Web GUI walkthrough (`2026-11-29-pihole-web-gui-demo`).

## What This Lab Includes
- **Official Pi-hole container** (`pihole/pihole:latest`) running on an isolated Docker bridge network (`10.53.29.0/24`) at `10.53.29.10`.
- **Two lightweight Alpine test clients**:
  - `workstation-01` (`10.53.29.20`)
  - `server-01` (`10.53.29.21`)
- **Traffic generator helper** (`scripts/generate_traffic.sh`) to send allowed and blocked DNS queries from both lab clients so the Dashboard, Query Log, and Top Lists populate immediately.

## Safety Defaults
- **Localhost-only host bindings:** The admin web GUI (`127.0.0.1:8053`) and DNS (`127.0.0.1:15353`) bind strictly to loopback (`127.0.0.1`). Never expose the Pi-hole admin GUI or port 53 to the public Internet.
- **DHCP disabled by default:** `FTLCONF_dhcp_active` is locked to `"false"`.
  > **Official DHCP Warning:** Never enable Pi-hole's DHCP server on a network that already has another active DHCP server. Always disable your router's DHCP server first and assign Pi-hole a static IP on its host OS before enabling DHCP in production.
- **No secrets in git:** `.env` is excluded via `.gitignore`. Copy `.env.example` to `.env` and set your own lab-only password before starting.

## Prerequisites
- Docker Engine with Docker Compose v2 (`docker compose`)
- Free localhost ports `8053/tcp` (Admin GUI) and `15353/tcp+udp` (DNS)

## Quick Start

1. Create your local `.env` file from the example template:
   ```bash
   cp .env.example .env
   # Edit .env and set PIHOLE_PASSWORD to a strong lab-only password
   ```

2. Start the disposable lab:
   ```bash
   docker compose up -d
   docker compose ps
   ```

3. Verify the running Pi-hole versions (observed in this demo: **Core v6.6**, **Web v6.6.1**, **FTL v6.9**):
   ```bash
   docker exec pihole-gui-demo pihole -v
   ```

4. Open the light-theme Admin Web GUI in your browser:
   - URL: `http://127.0.0.1:8053/admin/`
   - Sign in with the `PIHOLE_PASSWORD` value from your `.env` file.

5. Generate real allowed and blocked DNS queries from the lab clients:
   ```bash
   bash scripts/generate_traffic.sh
   ```

## Practice Tasks
1. **Inspect blocked vs. allowed queries:** Open **Query Log** (`/admin/queries`) and compare green allowed rows (`docs.pi-hole.net`) with red blocked rows (`doubleclick.net`, returning `0.0.0.0` / `::`).
2. **Explore long-term data filtering (v6):** Expand **Advanced filtering** at the top of Query Log to inspect date/time ranges, `Query on-disk data` (for queries older than 24 hours), and multi-field filters.
3. **Create a group and register clients:** Open **Groups** (`/admin/groups`) to add `Lab-Servers`, then add `10.53.29.20` and `10.53.29.21` under **Clients** (`/admin/groups/clients`).
4. **Solve a blocked-domain ticket:** Open **Domains** (`/admin/groups/domains`), add `analytics.s3.amazonaws.com` as an **Exact allow** rule, and verify resolution from `workstation-01`:
   ```bash
   docker exec pihole-demo-ws01 nslookup analytics.s3.amazonaws.com 10.53.29.10
   ```
5. **Add Local DNS and CNAME records:** Open **Settings > Local DNS Records** (`/admin/settings/dnsrecords`), add `pihole.lab.internal` -> `10.53.29.10`, `app01.lab.internal` -> `10.53.29.21`, and CNAME `dns.lab.internal` -> `pihole.lab.internal`, then verify:
   ```bash
   docker exec pihole-demo-ws01 nslookup app01.lab.internal 10.53.29.10
   docker exec pihole-demo-ws01 nslookup dns.lab.internal 10.53.29.10
   ```
6. **Check DHCP, Privacy, Gravity, and Diagnosis:** Review **Settings > DHCP** (confirm DHCP is off), **Settings > Privacy** (Levels 0–3), **Tools > Update Gravity**, and **Tools > Pi-hole diagnosis** (`/admin/messages`).

## Clean Teardown
Stop and remove all lab containers, the private `10.53.29.0/24` bridge network, and the named `pihole_etc` state volume:
```bash
docker compose down -v
```
Remove your local `.env` file if you no longer need it.

## Official Sources
- Pi-hole Documentation: https://docs.pi-hole.net/
- Pi-hole Docker Documentation: https://docs.pi-hole.net/docker/
- Official Pi-hole Docker Repository: https://github.com/pi-hole/docker-pi-hole
- Pi-hole + Unbound Recursive Resolver Guide (optional background): https://docs.pi-hole.net/guides/dns/unbound/

## Upstream source (vendored copy)

The software used in this demo is open source. A snapshot of its public repository (a shallow clone with the `.git` folder removed) is copied into this folder so the demo is reproducible. These are the project's own files under its own license; see each project for the current version.

| Project | Source | Commit | Copy |
|---|---|---|---|
| pi-hole/docker-pi-hole | https://github.com/pi-hole/docker-pi-hole | `7a8d396946c3925ed63c8eae8722c7a3371700e4` | [`upstream/docker-pi-hole/`](upstream/docker-pi-hole/) |

Files over 50 MB skipped for `docker-pi-hole`: none.
