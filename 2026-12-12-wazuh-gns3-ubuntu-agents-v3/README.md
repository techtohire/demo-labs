# Wazuh 4.14 SIEM & XDR on GNS3 with Two Ubuntu 24.04 Desktop Agents

Isolated local SOC lab demonstrating end-to-end endpoint monitoring and suspicious-activity detection using official **Wazuh v4.14.11** (Manager, OpenSearch Indexer, and Dashboard) integrated into **GNS3 2.2.63** with two graphical **Ubuntu 24.04 XFCE Desktop** agents (`ubuntu-desktop-01` and `ubuntu-desktop-02`) on RFC 5737 documentation subnet `192.0.2.0/24`.

## Upstream Projects
- **Wazuh:** https://github.com/wazuh/wazuh
- **Wazuh Docker (tested tag `v4.14.11`):** https://github.com/wazuh/wazuh-docker
- **GNS3 Server (tested `2.2.63`):** https://github.com/GNS3/gns3-server

## Lab Architecture (`192.0.2.0/24` — RFC 5737 Isolated Subnet)
| Node | Role | Address | Key Ports / Services |
|---|---|---|---|
| `wazuh-siem-01` | Wazuh 4.14.11 Manager + Indexer + Dashboard | `192.0.2.10/24` | `1514/TCP` (events), `1515/TCP` (enrollment), `443/TCP` (Dashboard), `9200/TCP` (Indexer) |
| `sw-soc-lan` | GNS3 Ethernet Switch | Layer 2 | Connects SIEM bridge + both Ubuntu Desktops |
| `ubuntu-desktop-01` | Ubuntu 24.04 XFCE Desktop Agent | `192.0.2.21/24` | `22/TCP` (SSH), `6080/TCP` (noVNC), `wazuh-agent v4.14.11`, Real-Time FIM on `/opt/finance-app` |
| `ubuntu-desktop-02` | Ubuntu 24.04 XFCE Desktop Agent | `192.0.2.22/24` | `22/TCP` (SSH), `6080/TCP` (noVNC), `wazuh-agent v4.14.11`, unprivileged user `analyst` |

## Observed Live Detections
| Agent | Scenario | Wazuh Rule IDs | Max Level | MITRE ATT&CK |
|---|---|---|---|---|
| `ubuntu-desktop-01` | SSH Brute Force (`192.0.2.22 -> 192.0.2.21`) | `5710`, `5760`, `5503`, `5712`, `5551` | **10** | `T1110`, `T1110.001`, `T1021.004` |
| `ubuntu-desktop-01` | Real-Time FIM (`/opt/finance-app` file drop & edit) | `554`, `550` | **7** | `T1565.001` |
| `ubuntu-desktop-02` | Unauthorized `sudo` + Backdoor User `svc_backdoor` | `5405`, `5901`, `5902`, `2947` | **8** | `T1548.003`, `T1136` |
| `ubuntu-desktop-02` | Custom SOC Rules (`rules/local_rules.xml`) | `100101`, `100102` | **12** | `T1059`, `T1046`, `T1552` |

## Files in This Folder
- `ubuntu-desktop/Dockerfile` & `ubuntu-desktop/start-desktop.sh` — Lightweight Ubuntu 24.04 XFCE Desktop GNS3 appliance with OpenSSH, `rsyslogd`, TigerVNC, and noVNC.
- `scripts/setup_gns3_wazuh.py` — Provisions the `wazuh-soc-gns3-lab` GNS3 project, links, interface labels, and RFC 5737 static IPs via GNS3 v2 REST API.
- `scripts/enroll_agent.sh` — Installs official `wazuh-agent` 4.x from `packages.wazuh.com`, enables real-time inotify FIM on `/opt/finance-app`, and enrolls each Ubuntu Desktop.
- `rules/local_rules.xml` — Custom MITRE-mapped Level 12 (`100101`) and Level 10 (`100102`) detection rules.
- `scripts/simulate_threats.py` — Lab-only simulator for all four suspicious activities plus OpenSearch alert verification.
- `docs/architecture.html` & `docs/detection_matrix.html` — Interactive light-theme HTML architecture and detection pipeline diagrams.

## Quick Reproduction
1. Clone upstream `https://github.com/wazuh/wazuh-docker` (`v4.14.11`), generate certificates with `generate-indexer-certs.yml`, and start `single-node` via `docker compose up -d`.
2. Create Linux bridge `br-wazuh-soc` with `192.0.2.1/24` + `192.0.2.10/24` and NAT forwarding.
3. Build `docker build -t ubuntu-desktop-wazuh:24.04 ubuntu-desktop/` and run `python3 scripts/setup_gns3_wazuh.py`.
4. Enroll both desktops: `./scripts/enroll_agent.sh ubuntu-desktop-01 ubuntu-desktop-01` and `./scripts/enroll_agent.sh ubuntu-desktop-02 ubuntu-desktop-02`.
5. Copy `rules/local_rules.xml` into `wazuh.manager:/var/ossec/etc/rules/local_rules.xml`, validate with `wazuh-analysisd -t`, and restart `wazuh-manager`.
6. Run `--ssh-brute`, `--fim`, `--sudo-user`, `--custom-rule`, and `--query-alerts` with `scripts/simulate_threats.py`, then inspect `https://192.0.2.10`.

## Scope & Safety Notice
All commands and simulations target strictly isolated local GNS3 containers on RFC 5737 documentation subnet `192.0.2.0/24`. Never run offensive or brute-force simulations against systems you do not own or have explicit authorization to test.
