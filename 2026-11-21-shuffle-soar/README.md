# Open Source SOAR on Docker: Shuffle SOAR End-to-End Lab (`2026-11-21-shuffle-soar`)

## What This Lab Is
A 100% local, self-hosted **Shuffle SOAR** (Security Orchestration, Automation, and Response) lab running on Docker Compose, paired with a lightweight local Python mock service (`lab_services.py`) simulating a Next-Generation Firewall (NGFW) blocklist API, a Threat Intelligence (TI) feed, and a SOC ticketing queue. All test data uses RFC 5737 documentation IPs (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`) and `lab.internal` hostnames.

## Requirements
- Docker + Docker Compose (tested on WSL Ubuntu 24.04 with Docker 29.9.3, Docker Compose v5.7.0)
- `vm.max_map_count >= 262144` (tested with `1048576`)
- At least 4 GB free RAM (OpenSearch JVM heap is configured for 3 GB by default)
- Python 3.10+ (standard library only — zero pip dependencies for `lab_services.py` and `setup_workflows.py`)

## Ports Used
| Service | Port | Purpose |
| --- | --- | --- |
| `shuffle-frontend` | `3001` (HTTP), `3443` (HTTPS) | Shuffle Web UI |
| `shuffle-backend` | `5001` | Shuffle REST API & Trigger Engine |
| `shuffle-opensearch` | `9200` | OpenSearch document & execution store |
| `lab_services.py` | `8899` | Local Mock NGFW, Threat Intel, and SOC Ticket API |

## Quickstart: Install & Run
1. Clone the official Shuffle repository and create native Linux storage directories (recommended on WSL to avoid 9p permission/mmap issues):
   ```bash
   git clone --depth 1 https://github.com/Shuffle/Shuffle.git
   sudo mkdir -p /var/lib/shuffle-soar-lab/{shuffle-database,shuffle-apps,shuffle-files}
   sudo chown -R 1000:1000 /var/lib/shuffle-soar-lab/shuffle-database
   sudo chmod -R 777 /var/lib/shuffle-soar-lab/{shuffle-apps,shuffle-files}
   ```
2. Point `DB_LOCATION`, `SHUFFLE_APP_HOTLOAD_LOCATION`, and `SHUFFLE_FILE_LOCATION` in `Shuffle/.env` to `/var/lib/shuffle-soar-lab/...`, then start the core stack:
   ```bash
   cd Shuffle
   docker compose -p shuffle-soar-lab up -d opensearch backend frontend orborus
   ```
3. Wait ~45–60s for OpenSearch to reach `GREEN` health, open `http://127.0.0.1:3001/`, and create your local administrator account.
4. Start the local mock NGFW / TI / Ticket API:
   ```bash
   python3 lab_services.py
   ```
5. Create the 3 SOAR playbooks via Shuffle's API:
   ```bash
   python3 setup_workflows.py
   ```

## Observed Results (from `evidence/`)
| Use Case | Workflow | Input | Result | Duration |
| --- | --- | --- | --- | --- |
| **UC1: IOC Extraction** | `01-IOC-Extraction-Triage` | Unstructured alert with `198.51.100.42`, `203.0.113.77`, and SHA-256 hash | `FINISHED` — extracted both IPv4s and SHA-256 hash as structured JSON (`evidence/wf1_ioc.json`) | ~10.2s |
| **UC2: NGFW Auto-Block** | `02-Webhook-Auto-Block-NGFW` | `{"src_ip": "198.51.100.42", "alert_name": "C2 Beacon Detected on edge-fw-01"}` | `FINISHED` — HTTP 201 Created on mock NGFW blocklist (`evidence/wf2_block.json`) | ~16.4s |
| **UC3: TI Enrichment (Malicious)** | `03-TI-Enrichment-Conditional-Response` | `{"src_ip": "203.0.113.77"}` | `FINISHED` — TI score 88 (`SSH_BRUTEFORCE`), blocked IP on NGFW, created `SOC-1001` (`critical`), skipped benign branch (`evidence/wf3a_malicious.json`) | ~16.4s |
| **UC4: TI Enrichment (Benign)** | `03-TI-Enrichment-Conditional-Response` | `{"src_ip": "192.0.2.15"}` | `FINISHED` — TI score 12 (`INTERNAL_SCANNER`), skipped firewall block & critical escalation, created `SOC-1002` (`low`) (`evidence/wf3b_benign.json`) | ~12.3s |

Final mock service state (`evidence/ngfw_blocklist.json`, `evidence/soc_tickets.json`):
- **Blocked IPs:** 2 (`198.51.100.42`, `203.0.113.77`)
- **SOC Tickets:** 2 (`SOC-1001` critical, `SOC-1002` low)

## Known Issues & Fixes
- **Docker Compose volume name collision:** Using `-p shuffle-soar-lab` isolates the project network and volume from any other Shuffle stack.
- **Shuffle API action `name` vs `label`:** When creating workflows via Shuffle's REST API, `name` must match the exact app function name (`parse_ioc`, `repeat_back_to_me`, `GET`, `POST`), while `label` holds the node's human-readable reference name (`$parse_alert_iocs`, `$lookup_threat_intel`).
- **OpenSearch cold boot:** First startup takes ~45–60s while OpenSearch initializes indices and reaches `GREEN`.

## Cleanup
```bash
cd Shuffle
docker compose -p shuffle-soar-lab stop
```
