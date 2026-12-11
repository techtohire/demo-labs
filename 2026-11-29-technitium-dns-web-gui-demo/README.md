# Technitium DNS Server Admin Web Console Lab (`2026-11-29-technitium-dns-web-gui-demo`)

Hands-on isolated lab for deploying **Technitium DNS Server** (authoritative and recursive DNS server with an integrated web management console) using official Docker Engine inside a dedicated Ubuntu 24.04 LTS VM, with loopback-only bindings (`127.0.0.1`) and DHCP disabled.

## Verified Software Versions

| Component | Observed Version / Digest |
|---|---|
| Technitium DNS Server | `v15.6.2` (`docker.io/technitium/dns-server:latest`) |
| Image Digest | `technitium/dns-server@sha256:eb48ac5c135f4ab936b536f74f853d53e15ab39ef37fdbc9598a089b90d9f245` |
| Query Logs App | `Query Logs (Sqlite)` `v9.1.3` (installed via Technitium App Store) |
| Guest OS | Ubuntu 24.04.5 LTS (isolated Hyper-V Generation 2 VM) |
| Docker Engine | `29.10.1` (`docker-ce` from official `download.docker.com/linux/ubuntu`) |
| Docker Compose | `v5.8.1` (`docker-compose-plugin`) |

## Safety & Network Scope

- **Loopback-only bindings:** The provided `docker-compose.yml` publishes only `127.0.0.1:5380/tcp` (web console) and `127.0.0.1:53/udp` + `127.0.0.1:53/tcp` (DNS service). Do not expose the admin console or open recursion to the public internet.
- **DHCP disabled:** Port `67/udp` and `network_mode: host` are intentionally omitted so the lab container never answers DHCP requests on your network.
- **Default credentials:** On first boot, Technitium DNS Server uses default username `admin` and a default password, and immediately prompts you to change it in the web console. Change it immediately and never commit credentials to Git.
- **Sample IPs:** All authoritative zone records use RFC 5737 documentation addresses (`192.0.2.10`, `192.0.2.20`) under `lab.internal`.

## Prerequisites (Inside Your Isolated Ubuntu 24.04 VM)

1. Install Docker Engine from the official Docker apt repository (not snap):
   ```bash
   sudo install -m 0755 -d /etc/apt/keyrings
   sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
   sudo chmod a+r /etc/apt/keyrings/docker.asc
   echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
   sudo apt-get update
   sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin dnsutils jq curl
   sudo usermod -aG docker "$USER"
   ```
2. Free port 53 **inside this isolated VM only** if `systemd-resolved` occupies the stub listener (do not modify DNS on your host machine):
   ```bash
   sudo systemctl stop systemd-resolved
   sudo systemctl disable systemd-resolved
   sudo rm -f /etc/resolv.conf
   printf "nameserver 1.1.1.1\nnameserver 8.8.8.8\n" | sudo tee /etc/resolv.conf > /dev/null
   ```

## Quick Start

1. Start Technitium DNS Server:
   ```bash
   docker compose up -d
   docker ps --filter "name=dns-server"
   ```
2. Verify loopback-only listening sockets:
   ```bash
   sudo ss -tulpn | grep -E ':(53|5380|67)\s'
   ```
3. Open the web console on `http://127.0.0.1:5380/` (from inside the VM or via an SSH local port forward `ssh -L 127.0.0.1:5380:127.0.0.1:5380 user@<vm-ip>`).
4. Complete the automatic **Change Password** modal on first boot.
5. Walk through the console:
   - **Settings:** Review General (`dns.lab.internal`), Web Service, Recursion (`AllowOnlyForPrivateNetworks`, DNSSEC validation enabled), Cache, Proxy & Forwarders, and Logging.
   - **Apps -> App Store:** Install **Query Logs (Sqlite)** (`v9.1.3`) to enable searchable GUI Query Logs.
   - **Zones -> Add Zone:** Create Primary zone `lab.internal`, then add:
     - `app.lab.internal` `A` `192.0.2.10`
     - `api.lab.internal` `A` `192.0.2.20`
     - `www.lab.internal` `CNAME` `app.lab.internal`
     - `lab.internal` (`@`) `TXT` `"v=lab1 owner=netops"`
   - **DNS Client:** Query `app.lab.internal` (`A`), `www.lab.internal` (`A`), `lab.internal` (`TXT`), and `technitium.com` (`A`, recursive with DNSSEC `AuthenticData: true`).
   - **Cache:** Inspect `<ROOT>` and browse `technitium.com` to view cached records, live TTL countdown, and DNSSEC status.
   - **Logs -> Query Logs:** Query all recent traffic and filter by `*.lab.internal`.

## Automated Verification

Export your updated admin password in an environment variable (never commit it) and run `verify.sh`:

```bash
export TECHNITIUM_ADMIN_PASS='your-lab-password'
chmod +x verify.sh
./verify.sh
```

Observed results from this lab:
- Container status: `healthy` (`{"server":"dns.lab.internal","status":"ok"}` via internal loopback healthcheck)
- Authoritative `A` lookup (`app.lab.internal`): `192.0.2.10` (`2 msec`)
- Authoritative `CNAME` lookup (`www.lab.internal`): `app.lab.internal` -> `192.0.2.10`
- Authoritative `TXT` lookup (`lab.internal`): `"v=lab1 owner=netops"`
- Recursive DNSSEC-validated lookup (`technitium.com`): resolved via root recursion (`181.56 ms` cold, `1 msec` cached)

## Cleanup / Stop Steps

To stop the container while preserving configuration volumes:
```bash
docker compose stop
```

To remove the container and lab volumes completely:
```bash
docker compose down -v
```

If running inside a dedicated Hyper-V lab VM, shut down the VM when finished (`Stop-VM -Name technitium-dns-gui-demo-vm`).

## Official Sources

- Technitium DNS Server: https://technitium.com/dns/
- Official Docker Compose example: https://github.com/TechnitiumSoftware/DnsServer/blob/master/docker-compose.yml
- Running Technitium DNS Server on Ubuntu Linux: https://blog.technitium.com/2017/11/running-technitium-dns-server-on-ubuntu-linux.html
- Docker Hub official image: `docker.io/technitium/dns-server:latest`

## Upstream source (vendored copy)

The software used in this demo is open source. A snapshot of its public repository (a shallow clone with the `.git` folder removed) is copied into this folder so the demo is reproducible. These are the project's own files under its own license; see each project for the current version.

| Project | Source | Commit | Copy |
|---|---|---|---|
| TechnitiumSoftware/DnsServer | https://github.com/TechnitiumSoftware/DnsServer | `9c16176002f17d88a255180d2668169411dc39e7` | [`upstream/DnsServer/`](upstream/DnsServer/) |

Files over 50 MB skipped for `DnsServer`: none.
