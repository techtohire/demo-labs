# AI Beacon Triage with Zeek, RITA v5, Local LLM (`qwen4-35b-a3b`), and VyOS 1.5 Containment


**Video:** [YouTube](https://youtu.be/3rfN1XYXc38)

**Before you run it:** copy `.env.example` to `.env` (mode 600) and point it at your own OpenAI-compatible endpoint serving a local model. Device credentials in this folder are the placeholder `ChangeMe-Lab-Passw0rd`; set `LAB_DEVICE_PASSWORD` (and `VYOS_LAB_PASSWORD` for the VyOS installer) and add your own SSH public key to the cloud-init `user-data` files. Upstream software (Zeek, RITA, ClickHouse, VyOS, FRRouting, Open vSwitch, GNS3, Ubuntu cloud images) is linked, never vendored.

> **Lab-Only Safety Notice:** Every packet, DNS lookup, HTTP request, and firewall rule in this project stays strictly inside an isolated GNS3 lab using RFC 1918 (`10.0.0.0/8`, `192.168.122.0/24`) and RFC 5737 (`198.51.100.0/24`) lab addresses and `.example` domains. The "beacon" is a benign Python HTTP check-in loop — no real malware is used and no public or third-party hosts are contacted.

## What This Lab Is

Statistical beacon hunters such as RITA are excellent at spotting periodic network check-ins, yet legitimate automation (package repository polling, health checks, telemetry, NTP) often scores just as high as real Command-and-Control (C2) beaconing. This lab demonstrates an end-to-end, live network detection and response (NDR) workflow built strictly from real virtual network devices — no Python simulators or synthetic log generators:

1. **Real passive SPAN capture:** An Open vSwitch branch switch (`ovs-br1`) mirrors real workstation traffic (`wkstn1` and `wkstn2`) to an IP-less, promiscuous NIC (`eth2`) on a dedicated Ubuntu 24.04 sensor VM running **Zeek 9.0.2** (`redef ignore_checksums = T;`).
2. **Statistical beacon scoring:** **RITA v5.1.2** with **ClickHouse 24.1.6** imports Zeek logs and scores candidate `(source, destination)` pairs on timing regularity, payload size consistency, duration, and histogram fit.
3. **Benign periodic control flow:** Alongside normal intranet browsing and a simulated C2 beacon on `wkstn1`, a second workstation (`wkstn2`) runs a tightly periodic APT repository check (`updates.corp-lab.example/dists/noble/InRelease` every 20s ±0.5s). RITA v5 scores **both** at `1.0000` (and actually ranks the benign APT check #1 `Critical`!).
4. **Local LLM triage (`qwen4-35b-a3b`):** Our Python triage tool (`triage/triage.py`) enriches RITA v5's candidates with Zeek `conn.log`, `http.log`, and `dns.log` telemetry and sends them to a local OpenAI-compatible `qwen4-35b-a3b` endpoint (`enable_thinking: false`). The model returns structured JSON verdicts (`LIKELY_BEACON` / `BENIGN_PERIODIC` / `NEEDS_REVIEW`), confidence, concrete evidence, MITRE ATT&CK technique IDs, and proposed **VyOS 1.5** firewall commands.
5. **Deterministic validation, human approval, verification, and rollback:** A validator (`triage/models.py`) audits the model's proposed VyOS 1.5 commands for syntax or targeting mistakes before prompting the human operator (`[y/N]`). Upon approval, Netmiko applies the drop rule on edge router `vyos-r1`, verifies containment via both VyOS packet counters and fresh Zeek logs (`S0` drops on the beacon while normal browsing and benign APT checks keep returning HTTP `200`), and cleanly rolls back to baseline.

---

## Topology

```text
                       +------------------+
                       |       nat0       |
                       | 192.168.122.0/24 |
                       +--------+---------+
                                | eth0 (DHCP)
                       +--------+---------+
                       |      sensor      |
                       |  Ubuntu 24.04    |
                       | Zeek + RITA v5   |
                       +---+----------+---+
                 eth1      |          | eth2 (SPAN, NO IP, promisc)
             10.20.0.50/24 |          |
                           | eth3     | eth4 (OVS mirror out)
  +------------+ eth1  +---+----------+---+  eth0  +-----------+  eth1    +------------+  eth1    +-----------+  eth1    +------------------+
  |   wkstn1   +-------+     ovs-br1      +--------+  vyos-r1  +----------+  frr-core  +----------+  vyos-r2  +----------+      c2srv       |
  | 10.20.0.10 |       | Open vSwitch L2  |        | 10.20.0.1 |10.12.0/30|  AS 65001  |10.23.0/30|  AS 65002 |198.51.100|  198.51.100.10   |
  |  (beacon)  |       |   10.20.0.0/24   |        | OSPF A0   |  OSPF    | OSPF+eBGP  |   eBGP   |  198.51.  |   .0/24  |  198.51.100.20   |
  +------------+       | Mirror:          |        | Firewall  |          | 10.255.0.2 |          |  100.1/24 |          |  198.51.100.30   |
                       | eth1,eth2 -> eth4|        +-----------+          +------------+          +-----------+          | (nginx + dnsmasq)|
  +------------+ eth2  |                  |                                                                              +------------------+
  |   wkstn2   +-------+                  |
  | 10.20.0.20 |       +------------------+
  | (benign    |
  |  periodic) |
  +------------+
```

### Traffic Profiles & Addressing

| Flow | Source | Destination | Domain (Lab DNS `198.51.100.20:53`) | Pattern | Expected Triage |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Simulated C2 Beacon | `wkstn1` (`10.20.0.10`) | `198.51.100.10:8080` | `cdn-sync.telemetry-lab.example` | `15s ± 1s`, `SyncAgent/0.1`, `/api/v1/checkin?host=wkstn1&seq=N`, fixed `40B` JSON | `LIKELY_BEACON` (`T1071.001`) -> Contain via `vyos-r1` rule `100` |
| Benign Periodic Control | `wkstn2` (`10.20.0.20`) | `198.51.100.30:80` | `updates.corp-lab.example` | `20s ± 0.5s`, `Debian APT-HTTP/1.3 (2.7.14)`, `/dists/noble/InRelease`, fixed `960B` | `BENIGN_PERIODIC` (`NONE`) -> Do **not** block |
| Normal Intranet Browsing | `wkstn1`, `wkstn2` | `198.51.100.20:80` | `portal.corp-lab.example` | Irregular `8–35s` + bursts, Firefox UA, 5 varied pages (`633B–36,585B`) | No block (normal browsing) |

### VyOS 1.5 Containment Convention (`vyos-r1`)

- Hook: `firewall ipv4 forward filter` with `default-action accept`
- Rule `10`: baseline `accept` for `state established` and `state related`
- Rules `100`–`199`: reserved for AI triage containment drops (`action drop`, `source address`, `destination address`, `description`, `log`)
- Full addressing and cabling plan: [`topology/addressing.md`](topology/addressing.md)

---

## Pinned Versions, Checksums & Upstream Links

No upstream repositories, container blobs, or VM disk images are committed in this repo — every artifact is fetched from its official upstream release and verified by SHA-256 or container digest.

| Component | Upstream Link | Pinned Version / Tag | SHA-256 / Repo Digest |
| :--- | :--- | :--- | :--- |
| GNS3 Server | https://github.com/GNS3/gns3-server | `2.2.63` | Host lab VM installation |
| VyOS Rolling Nightly (`vyos-r1`, `vyos-r2`) | https://github.com/vyos/vyos-nightly-build/releases/tag/2026.12.15-0019-rolling | `2026.12.15-0019-rolling` | ISO: `a3f29f4559ec2a443f370cacefa5d0037534b2af144013a1b0c63ac6c5d76750` |
| Ubuntu 24.04 LTS Cloud Image (`sensor`, `frr-core`, `wkstn1`, `wkstn2`, `c2srv`) | https://cloud-images.ubuntu.com/releases/24.04/release-20261213/ | `release-20261213` | `ce8aacfc51dca2628edf87901336f21d0443bb9961d8523e727f33d76c2c77e2` |
| Open vSwitch GNS3 Appliance (`ovs-br1`) | https://hub.docker.com/r/gns3/openvswitch | `gns3/openvswitch:latest` | `sha256:e06fc817d0030753014aee0399ca229adfa56bbe477cc4081a5f42cbb003112d` |
| FRR (`frr-core`) | Ubuntu 24.04 official `noble` repo | `frr=8.4.4-1.1ubuntu6.8` | Ubuntu signed apt repository |
| nginx / dnsmasq (`c2srv`) | Ubuntu 24.04 official `noble` repo | `nginx=1.24.0-2ubuntu7.23`, `dnsmasq=2.91-0ubuntu0.24.04.2` | Ubuntu signed apt repository |
| Zeek (`sensor`) | https://download.opensuse.org/repositories/security:/zeek/xUbuntu_24.04/ | `zeek=9.0.2-0` | Official OBS `security:zeek` GPG key |
| RITA v5 (`sensor`) | https://github.com/activecm/rita/releases/tag/v5.1.2 | `v5.1.2` | Tarball: `c77d99842877439dac5b460b4b17d081f21e32eab40263dfade32ccc81afaec0`<br>Image: `ghcr.io/activecm/rita@sha256:a2bb0ef6185e33780dbc3ce7d86e38ac7a65c98e729e17510fe29717eb34b76a` |
| ClickHouse (`sensor`, via RITA compose) | https://hub.docker.com/r/clickhouse/clickhouse-server | `24.1.6` | `sha256:01e7e0649effc174327c73582e7b4ed05499f71ba67e4ce0bc1e97b465844024` |
| syslog-ng (`sensor`, via RITA compose) | https://github.com/linuxserver/docker-syslog-ng | pinned by digest | `sha256:45107833d3b07c9356da3619609e97ff13c86c87e96144f0c6d07ef3a6212437` |
| Docker Engine / Compose (`sensor`) | https://download.docker.com/linux/ubuntu | `docker-ce=5:29.10.2-1~ubuntu.24.04~noble`, `docker-compose-plugin=5.8.1-1~ubuntu.24.04~noble` | Official Docker APT GPG key |
| Sensor Python Venv (`sensor/requirements.txt`) | https://pypi.org/ | `requests==2.32.3`, `netmiko==4.5.0`, `python-dotenv==1.0.1`, `rich==13.9.4`, `pydantic==2.10.6` | Full `pip freeze` in [`sensor/versions_sensor.md`](sensor/versions_sensor.md) |
| Local LLM (operator-hosted) | https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF | `qwen4-35b-a3b` (`UD-IQ2_XS`, `llama.cpp` `llama-server`) | Endpoint configured in `.env` (never committed) |

Detailed manifests: [`topology/versions.md`](topology/versions.md) and [`sensor/versions_sensor.md`](sensor/versions_sensor.md).

---

## Repository Layout

```text
.
├── .env.example                 # Placeholder LLM endpoint/key template (copy to .env, chmod 600)
├── topology/                    # VyOS/Ubuntu image builders, GNS3 REST builder, OVS mirror script, cloud-init seeds
├── devices/                     # VyOS 1.5 (.set) and FRR routing/firewall configs + push & verify scripts
├── traffic/                     # c2srv (dnsmasq + nginx), beacon.py, benign_periodic.py, normal_browse.py, systemd units
├── sensor/                      # Zeek 9.0.2 installer + local.zeek, RITA v5.1.2 installer, rita_import.sh, rita_export.py
├── triage/                      # LLM client, Pydantic models + VyOS 1.5 validator, prompts.py, vyos_fw.py, triage.py CLI
├── demo/                        # Step-by-step light-theme-friendly live demo scripts (01..05)
├── tests/                       # Live E2E test suite (test_01..04 + run_e2e_tests.sh) and observed results.md
├── prompts/PROMPTS.md           # Exact system & user prompts sent to qwen4-35b-a3b and verbatim observed responses
└── evidence/                    # Redacted live outputs (GNS3, OVS mirror, Zeek logs, RITA v5, LLM JSON, VyOS counters)
```

---

## How to Build & Run

### 1. Configure Credentials & Local LLM Endpoint

Copy `.env.example` to `~/rita-lab/.env` inside the GNS3 lab host and set strict `600` permissions:

```bash
cp .env.example ~/rita-lab/.env
chmod 600 ~/rita-lab/.env
# Edit ~/rita-lab/.env with your operator-hosted LLM_BASE_URL, LLM_API_KEY, LLM_MODEL=qwen4-35b-a3b
# Optionally export LAB_DEVICE_PASSWORD='<LAB_DEVICE_PASSWORD>' for lab router SSH access
```

Never commit `.env`, echo its contents, or paste endpoint URLs/keys into logs.

### 2. Build the Live GNS3 Topology & OVS SPAN Mirror

Follow [`topology/runbook_section.md`](topology/runbook_section.md):

```bash
./topology/download_vyos.sh
python3 ./topology/install_vyos.py
./topology/build_ubuntu_images.sh
python3 ./topology/build_gns3.py
./topology/configure_ovs_mirror.sh
```

Copy `~/rita-lab/.env` (mode `600`) and your lab SSH keypair onto `sensor` (IP recorded in `~/rita-lab/sensor_ip.txt`).

### 3. Deploy OSPF/eBGP Routing, Server & Traffic, and Sensor Stack

On `sensor`:

```bash
# Install Zeek 9.0.2, Docker + RITA v5.1.2 + ClickHouse 24.1.6, and Python .venv
bash ~/rita-lab/sensor/install_zeek.sh
bash ~/rita-lab/sensor/install_rita.sh
python3 -m venv ~/rita-lab/.venv && ~/rita-lab/.venv/bin/pip install -r ~/rita-lab/sensor/requirements.txt

# Push VyOS 1.5 and FRR configs and verify routing
~/rita-lab/.venv/bin/python ~/rita-lab/devices/push_configs.py
bash ~/rita-lab/devices/verify_routing.sh

# Deploy c2srv (dnsmasq + nginx) and workstation traffic generators
bash ~/rita-lab/traffic/deploy_traffic.sh
```

Let traffic run for at least 10–12 minutes so RITA v5 has enough connection intervals to score periodicity reliably.

### 4. Step Through the Live Demo Scripts (Light-Theme Friendly)

Each script under [`demo/`](demo/) echoes every command before executing it using dark, light-background-safe ANSI colors:

```bash
bash ~/rita-lab/demo/01_verify_topology_and_routing.sh
bash ~/rita-lab/demo/02_verify_ovs_mirror_and_zeek.sh
bash ~/rita-lab/demo/03_run_rita_import_and_export.sh
bash ~/rita-lab/demo/04_ai_triage_and_contain.sh
bash ~/rita-lab/demo/05_verify_and_rollback.sh
```

### 5. Run the Full Automated End-to-End Test Suite

```bash
bash ~/rita-lab/tests/run_e2e_tests.sh
```

---

## What We Observed (Live Lab Results)

Full verbatim outputs are recorded in [`tests/results.md`](tests/results.md), [`prompts/PROMPTS.md`](prompts/PROMPTS.md), and [`evidence/`](evidence/).

### 1. RITA v5 Statistical Scoring vs. Ground Truth

Over a 24-minute live OVS SPAN capture (`41,594+` mirrored packets on `ovs-br1` -> `sensor eth2`, `0` Zeek drops), **RITA v5.1.2** scored the four HTTP flows as follows (see [`evidence/03_rita_v5_scoring.txt`](evidence/03_rita_v5_scoring.txt) and [`evidence/04_rita_export.json`](evidence/04_rita_export.json)):

| Rank | Flow (`src -> dst`) | FQDN | RITA Severity | RITA Beacon Score | Conns | Median Interval (MAD) | Ground Truth |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| **#1** | `10.20.0.20 -> 198.51.100.30:80` | `updates.corp-lab.example` | **Critical** | **`1.0000`** | 76 | `20.01s` (`0.267s`) | **Benign periodic APT control** (`Debian APT-HTTP/1.3`, `/dists/noble/InRelease`, `960B`) |
| **#2** | `10.20.0.10 -> 198.51.100.10:8080` | `cdn-sync.telemetry-lab.example:8080` | **High** | **`1.0000`** | 86 | `15.20s` (`0.607s`) | **Simulated C2 beacon** (`SyncAgent/0.1`, `/api/v1/checkin?host=wkstn1&seq=N`, `40B`) |
| #3 | `10.20.0.20 -> 198.51.100.20:80` | `portal.corp-lab.example` | Low | `0.6550` | 106 | `13.18s` (`10.609s`) | Normal intranet browsing (Firefox, 5 pages, `633B–34,875B`) |
| #4 | `10.20.0.10 -> 198.51.100.20:80` | `portal.corp-lab.example` | Low | `0.6540` | 97 | `14.61s` (`11.912s`) | Normal intranet browsing (Firefox, 5 pages, `633B–36,585B`) |

Notice the key operational lesson: **RITA v5 ranked the benign APT poller #1 Critical** — above the actual simulated beacon — because `InRelease` triggered `mime_type_mismatch:76` alongside a `1.0000` periodicity score. Blindly auto-blocking RITA's #1 alert would have broken package updates while missing the real threat.

### 2. Local LLM (`qwen4-35b-a3b`) Verdicts & Containment Verification

In the live E2E run (`e2e_20261216T074410Z`, `52.73s`, `5,455` prompt / `1,774` completion tokens, `enable_thinking=false`; full raw artifact in [`evidence/05_llm_triage_result.json`](evidence/05_llm_triage_result.json)):

- **Benign control (`10.20.0.20 -> 198.51.100.30`):** `qwen4-35b-a3b` overrode RITA's #1 Critical score and returned **`BENIGN_PERIODIC`** (`conf=0.92`, `mitre=NONE`, `proposed_vyos_commands=[]`), citing `Debian APT-HTTP/1.3 (2.7.14)` and `/dists/noble/InRelease`.
- **Simulated beacon (`10.20.0.10 -> 198.51.100.10`):** Classified **`LIKELY_BEACON`** (`conf=0.95`, `mitre=T1071.001`) and proposed 5 valid **VyOS 1.5** commands (0 validator warnings or errors):
  ```text
  set firewall ipv4 forward filter rule 100 action drop
  set firewall ipv4 forward filter rule 100 description 'C2 beacon: 10.20.0.10 to 198.51.100.10 SyncAgent checkin'
  set firewall ipv4 forward filter rule 100 source address 10.20.0.10
  set firewall ipv4 forward filter rule 100 destination address 198.51.100.10
  set firewall ipv4 forward filter rule 100 log
  ```
- **Containment verification (`triage.py verify --rule 100 --window 50`, [`evidence/06_vyos_containment_verify_rollback.txt`](evidence/06_vyos_containment_verify_rollback.txt)):**
  - `vyos-r1` rule `100` drop counters incremented `3 -> 14 pkts (+11), 180 -> 840 bytes (+660)` (reaching `15 pkts / 900 bytes` during live probe).
  - Fresh Zeek logs showed `10.20.0.10 -> 198.51.100.10`: `conn_states={'S0': 3}, SF=0, HTTP 200=0` (**BLOCKED**), and live `curl` timed out.
  - Meanwhile, normal portal traffic (`* -> 198.51.100.20`) recorded `SF=13, HTTP 200=9` (**ALLOW OK**) and benign APT updates (`* -> 198.51.100.30`) recorded `SF=3, HTTP 200=3` (**ALLOW OK**).
- **Rollback verification (`triage.py rollback --rule 100 --verify-restore`):**
  - Removed rule `100`, restored clean baseline (`rule 10` + `default accept`), and confirmed beacon connectivity resumed (`SF=2, HTTP 200=2`, live `curl` HTTP `200`).
- **End-to-end suite (`tests/run_e2e_tests.sh`):** **25 passed, 0 failed** (`4m 51s`, `LOG_LEAKS: []`).

---

## Honest Evaluation of `qwen4-35b-a3b`

Across two live runs (12.3-minute initial run and 24-minute E2E run), `qwen4-35b-a3b` consistently separated the simulated C2 beacon from the benign periodic APT control and produced 100% valid VyOS 1.5 `firewall ipv4 forward filter` syntax. It also exhibited five concrete, real-world quirks that show why deterministic validation and human review remain non-negotiable:

1. **Markdown code fences despite strict-JSON instructions:** In both runs, the model wrapped its JSON payload in ```` ```json ... ``` ```` fences even though the system prompt explicitly forbade markdown fences. Our parser (`triage/models.py`) detects, strips, and logs this transparently in `parse_notes`.
2. **Output truncation at `max_tokens=2048`:** On our first live test with `max_tokens=2048`, verbose evidence lists (7–8 bullets per flow) caused JSON truncation midway through flow #4 (`6,802` chars). Raising `--max-tokens` to `4096` and requesting 3–5 concise bullets resolved this cleanly.
3. **Minor off-by-one factual slip:** In Run 1, the model's reasoning cited `seq=0 through seq=45` when the actual Zeek HTTP URIs in the prompt were `seq=1` through `seq=46`.
4. **Schema coercion on normal browsing:** Because the verdict schema only provides three enum labels (`LIKELY_BEACON`, `BENIGN_PERIODIC`, `NEEDS_REVIEW`), the model assigned `BENIGN_PERIODIC` to both irregular normal portal browsing flows while accurately explaining in its reasoning that their high variance (`MAD 10.6s–13.9s`) reflects normal human web browsing rather than periodic automation. Adding a fourth `BENIGN_NORMAL` label would make future schemas cleaner.
5. **Misinterpreting historical `S0` states in cumulative logs:** In the E2E run, the cumulative live Zeek log contained `12 S0` (SYN-SENT) records left over from our earlier containment test window on `vyos-r1`. The model cited those `12 S0` states as evidence of "rapid reconnection attempts" rather than recognizing they came from an earlier firewall block.

---

## Limits & Caveats

- **Cleartext HTTP lab design:** This lab uses cleartext HTTP so Zeek `http.log` exposes full `Host`, URI, `User-Agent`, and response body lengths. Production C2 increasingly uses HTTPS/TLS or DoH, where defenders rely on TLS SNI, JA4/JA3 fingerprints, certificate anomalies, DNS query patterns, and endpoint telemetry rather than cleartext HTTP URIs.
- **RITA v5 HTTP/SNI destination IP behavior:** In RITA v5, HTTP/SNI entries store `dst=::` in the top-level view and record resolved server IPs in ClickHouse `threat_mixtape.server_ips`; `sensor/rita_export.py` resolves `server_ips` (with Zeek fallback) and filters `conn.log` by destination port so DNS on `198.51.100.20:53` does not pollute HTTP `:80` timing statistics.
- **Resource & scope bounds:** Sized for a single branch LAN (`9.5 GiB` total QEMU RAM across 7 VMs + OVS container) with a local 35B MoE quantized model (`~53s` per 4-flow batch). Production SOC pipelines should keep human approval gates, deterministic firewall syntax validators, and pre-change snapshots before any automated edge blocking.
