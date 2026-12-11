# Arkime Web GUI Local Sandbox Lab

Companion lab for the **Arkime Web GUI: Browser-Based Packet Capture and Session Browser** product demo.

This lab runs the official **OpenSearch 2.18.0** and **Arkime v6.9.2** (`ghcr.io/arkime/arkime/arkime:v6-latest`) container images locally via Docker Compose, generates a safe 116-packet synthetic capture using only RFC 5737 documentation IP addresses, ingests the capture with Arkime Capture, and serves the Arkime Viewer Web GUI on `http://127.0.0.1:8005`.

## What Is Included

- `docker-compose.yml` — Single-node OpenSearch (`arkime-demo-opensearch`), Arkime Viewer (`arkime-demo-viewer` on `127.0.0.1:8005`), and an on-demand `arkime-demo-tools` profile for database init, user creation, and PCAP ingestion.
- `etc/config.ini` — Minimal Arkime configuration pointing Viewer and Capture to OpenSearch (`http://arkime-demo-opensearch:9200`), explicit `/opt/arkime/parsers` and `/opt/arkime/plugins`, digest authentication, and shared `/opt/arkime/raw` PCAP storage.
- `generate_pcap.py` — Pure-Python generator that builds `pcap/lab-sample.pcap` (116 packets, 20 sessions across DNS, HTTP, SSH, ICMP, and TCP RST using only RFC 5737 IPs: `192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`).
- `setup.sh` — Reproducible end-to-end startup script for Ubuntu / WSL2 Docker.
- `evidence/` — Captured screenshots of the live Arkime v6.9.2 Web GUI views (`Sessions`, DNS/HTTP filters, `Session Detail`, `Packet Bytes` natural & hex, `SPI View`, `Connections`, and `Files`).

## Requirements

- Linux or WSL2 Ubuntu 24.04 with Docker Engine and Docker Compose v2
- Python 3 (only to run `generate_pcap.py`)
- Free local TCP port `8005` on `127.0.0.1`
- No cloud accounts, no paid licenses, no external network traffic

## Quick Start

1. Generate the safe RFC 5737 synthetic PCAP:
   ```bash
   python3 generate_pcap.py
   ```

2. Run the setup script to start OpenSearch, initialize the Arkime schema, create the local lab admin user, ingest `lab-sample.pcap`, and start Viewer:
   ```bash
   bash setup.sh
   ```

3. Open the Arkime Web GUI in your browser:
   - URL: `http://127.0.0.1:8005/sessions?date=6`
   - Local lab username: `admin`
   - Local lab password: `arkime-lab-demo` (local sandbox default only; never reuse in production)

## Try These Search Expressions in the Web GUI

- `protocols == dns` (returns 8 DNS query/response sessions to `198.51.100.53:53`)
- `protocols == http` (returns 6 HTTP sessions across ports `80` and `8080`)
- `ip.src == 192.0.2.10 && port.dst == 80` (returns 2 HTTP sessions from `192.0.2.10` to `198.51.100.80:80`)
- `port.dst == 8443` (returns 2 TCP connection-refused sessions with `SYN=1`, `RST=1`, `0` databytes)

## Observed Sandbox Results

- **Arkime Version:** `6.9.2` (`ghcr.io/arkime/arkime/arkime:v6-latest`)
- **OpenSearch Version:** `2.18.0` (`opensearchproject/opensearch:2.18.0`)
- **Ingested Packets:** `116` received, `0` dropped
- **Indexed Sessions:** `20` total (`tcp: 10`, `udp: 8`, `icmp: 2`, with L7 parsers tagging `dns: 8`, `http: 6`, `ssh: 2`)
- **Stored PCAP File:** File `#101` on node `arkime-demo` (`/opt/arkime/raw/arkime-demo-261129-00000101.pcap.gz`, `3,518` bytes compressed)

## Cleanup

Stop and remove the containers while keeping the local OpenSearch volume:
```bash
docker compose down
```

Stop and remove both the containers and the local OpenSearch data volume:
```bash
docker compose down -v
```

## Official Sources

- Arkime home and overview: https://arkime.com/
- Arkime configuration settings reference: https://arkime.com/settings
- Arkime with Docker documentation: https://arkime.com/docker
- Official Arkime GitHub repository: https://github.com/arkime/arkime

## Upstream source (vendored copy)

The software used in this demo is open source. A snapshot of its public repository (a shallow clone with the `.git` folder removed) is copied into this folder so the demo is reproducible. These are the project's own files under its own license; see each project for the current version.

| Project | Source | Commit | Copy |
|---|---|---|---|
| arkime/arkime | https://github.com/arkime/arkime | `1804d829b3ef47f40a877c91c8afc1fcf6125d2f` | [`upstream/arkime/`](upstream/arkime/) |

Files over 50 MB skipped for `arkime`: none.
