# AI Change Copilot with Nornir + NAPALM (Live GNS3 Lab)


**Video:** [YouTube](https://youtu.be/vHKbsMe3Ubo)

**Before you run it:** copy `.env.example` to `.env` (mode 600) and point it at your own OpenAI-compatible endpoint serving a local model. Device credentials in this folder are the placeholder `CHANGE-ME-lab-password`; set `LAB_DEVICE_PASSWORD` (and `VYOS_LAB_PASSWORD` for the VyOS installer) and add your own SSH public key to the cloud-init `user-data` files. Upstream software (Nornir, NAPALM, napalm-vyos, VyOS, FRRouting, Open vSwitch, GNS3, Ubuntu cloud images) is linked, never vendored.

An end-to-end, live-router **AI Change Copilot** built with **Nornir**, **NAPALM** (`napalm-vyos`), and a local **Qwen4-35B-A3B** (`qwen4-35b-a3b`) OpenAI-compatible endpoint running against real **VyOS** and **Ubuntu FRR** routers in **GNS3 2.2.63**.

No simulators, no mock NAPALM drivers, and no hardcoded LLM outputs are used anywhere in this lab.

---

## What It Does

Every network change passes through an eight-stage safety pipeline (`copilot/copilot.py`):

1. **Change Ticket In**: Reads a plain-English change ticket (`copilot/tickets/*.txt`).
2. **LLM Config Draft**: Sends the ticket plus Nornir inventory context to `qwen4-35b-a3b` (`chat_template_kwargs: {"enable_thinking": false}`), requesting strict JSON with VyOS `set`/`delete` commands.
3. **Real NAPALM Dry Run (No Commit)**: Loads the candidate onto the live VyOS router (`load_merge_candidate`), captures the real `compare_config()` diff, and discards the candidate (`discard_config`). If VyOS rejects invalid syntax (`MergeConfigException`), the exact router error can be fed back to the LLM for correction (`STEP 3b`).
4. **LLM Risk Review of the Real Diff**: Sends the actual `compare_config()` diff (not just the ticket) to `qwen4-35b-a3b`, which classifies it as `SAFE` or `RISKY` with an explanation citing specific diff lines.
5. **Human Approval Gate**: Displays the diff and risk verdict and waits for interactive human approval (`Approve commit? [y/N]: `). Declining discards the candidate and exits with zero device changes.
6. **NAPALM Commit**: Applies and commits the approved configuration via `nornir_napalm`.
7. **Nornir Post-Checks**: Runs real NAPALM getters on the target router — `get_bgp_neighbors()` (with a convergence grace window), `get_interfaces()`, and `ping()` against peer and advertised prefixes.
8. **Automatic NAPALM Rollback**: If any post-check fails after commit, automatically executes `rollback()` on the affected router and re-runs post-checks (`STEP 8b`) to confirm clean restoration to the pre-change healthy baseline.

---

## Lab Topology & Addressing Plan

All addresses use RFC 1918 private space (`10.0.0.0/8`, `192.168.122.0/24`) and RFC 5737 documentation prefixes (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`).

```text
                           +------------------+
                           |    GNS3 NAT      |
                           | 192.168.122.0/24 |
                           +--------+---------+
                                    | (eth0 DHCP)
                           +--------+---------+
                           |       ctrl       |
                           |   Ubuntu 24.04   |
                           |  Nornir + NAPALM |
                           +--------+---------+
                                    | eth1 (10.10.0.10/24)
                                    |
     +------------------------------+------------------------------+
     |                     ovs-sw1 (eth0..eth4)                    |
     |                  Management LAN 10.10.0.0/24                |
     +------+-----------------+------------------+-----------------+
            | eth1            | eth2             | eth3            | eth4
            |                 |                  |                 |
       eth0 | 10.10.0.11      | eth0 10.10.0.12  | eth0 10.10.0.13 | eth0 10.10.0.14
     +------+------+   eth1   +------+------+    |                 |
     |   vyos-r1   +----------+   vyos-r2   |    |                 |
     |  AS 65001   | OSPF A0  |  AS 65002   |    |                 |
     | 10.255.0.1  |10.12.0/30| 10.255.0.2  |    |                 |
     +--+-------+--+          +--+-------+--+    |                 |
   eth2 |       | eth3      eth3 |       | eth2  |                 |
10.13.0.1   10.14.0.1     10.23.0.1  10.24.0.1   |                 |
        |       |                |       |       |                 |
        | (eBGP)|   (Ticket 1)   |(Tkt 3)| (eBGP)|                 |
        |       +----------------+-------+-------+--------+        |
        |                        |       |       |        |        |
        +-------------+   +------+       +-------+----+   |        |
                      |   |                      |    |   |        |
                 eth1 |   | eth2                 |eth1|eth2        |
             10.13.0.2|   |10.23.0.2             |    |            |
                +-----+---+-----+          +-----+----+----+       |
                |    frr-r3     |          |    frr-r4     |       |
                |   AS 65003    |          |   AS 65004    |       |
                |  10.255.0.3   |          |  10.255.0.4   |       |
                | 198.51.100/24 |          | 203.0.113/24  |       |
                +---------------+          +---------------+
```

### Routers, ASNs & Advertised Prefixes

| Node | Role | OS / Appliance | Management IP | BGP ASN | Loopback (`lo`) | Advertised Prefix (`dum0`) |
| :--- | :--- | :--- | :--- | :---: | :--- | :--- |
| `ctrl` | Control node | Ubuntu 24.04 Cloud | `10.10.0.10/24` (`eth1`), NAT DHCP (`eth0`) | — | — | — |
| `vyos-r1` | Edge router 1 (NAPALM) | VyOS Rolling Nightly | `10.10.0.11/24` (`eth0`) | `65001` | `10.255.0.1/32` | `192.0.2.1/24` (`192.0.2.0/24`) |
| `vyos-r2` | Edge router 2 (NAPALM) | VyOS Rolling Nightly | `10.10.0.12/24` (`eth0`) | `65002` | `10.255.0.2/32` | `10.200.2.1/24` (`10.200.2.0/24`) |
| `frr-r3` | External BGP peer 1 | Ubuntu 24.04 + FRR | `10.10.0.13/24` (`eth0`) | `65003` | `10.255.0.3/32` | `198.51.100.1/24` (`198.51.100.0/24`) |
| `frr-r4` | External BGP peer 2 | Ubuntu 24.04 + FRR | `10.10.0.14/24` (`eth0`) | `65004` | `10.255.0.4/32` | `203.0.113.1/24` (`203.0.113.0/24`) |
| `ovs-sw1` | Management L2 switch | Open vSwitch Docker | L2 bridge (`eth0`–`eth4`) | — | — | — |
| `nat0` | Internet gateway | GNS3 built-in NAT | `192.168.122.1/24` | — | — | — |

### Point-to-Point Links

| Link | Endpoint A | Endpoint B | Baseline State / Role |
| :--- | :--- | :--- | :--- |
| Core OSPF | `vyos-r1 eth1` (`10.12.0.1/30`) | `vyos-r2 eth1` (`10.12.0.2/30`) | OSPF Area 0 (`Full/-` in baseline) |
| eBGP R1–R3 | `vyos-r1 eth2` (`10.13.0.1/30`) | `frr-r3 eth1` (`10.13.0.2/30`) | eBGP AS 65001 <-> AS 65003 (`Established` in baseline) |
| eBGP R2–R4 | `vyos-r2 eth2` (`10.24.0.1/30`) | `frr-r4 eth1` (`10.24.0.2/30`) | eBGP AS 65002 <-> AS 65004 (`Established` in baseline) |
| eBGP R1–R4 | `vyos-r1 eth3` (`10.14.0.1/30`) | `frr-r4 eth2` (`10.14.0.2/30`) | **Ticket 1**: `frr-r4` pre-configured (`Active`), `vyos-r1` adds neighbor |
| eBGP R2–R3 | `vyos-r2 eth3` (`10.23.0.1/30`) | `frr-r3 eth2` (`10.23.0.2/30`) | **Ticket 3**: `frr-r3` unconfigured for BGP -> triggers post-check failure & rollback |

See [`topology/addressing.md`](topology/addressing.md) for deterministic QEMU MAC mappings and full node specs.

---

## Pinned Versions & Upstream Links

No upstream repositories, ISO images, or qcow2 disk images are committed in this repo. Everything is pinned to exact verifiable upstream artifacts (full `pip freeze` in [`topology/versions.md`](topology/versions.md)):

| Component | Exact Pin | Upstream Source / Verification |
| :--- | :--- | :--- |
| **GNS3 Server** | `2.2.63` | https://github.com/GNS3/gns3-server |
| **VyOS Rolling Nightly** (`vyos-r1`, `vyos-r2`) | Tag `2026.12.15-0019-rolling` (Build UUID `fa5c0618-f8d8-427f-8386-cd83f39a4531`) | [vyos-2026.12.15-0019-rolling-generic-amd64.iso](https://github.com/vyos/vyos-nightly-build/releases/download/2026.12.15-0019-rolling/vyos-2026.12.15-0019-rolling-generic-amd64.iso)<br>SHA-256: `a3f29f4559ec2a443f370cacefa5d0037534b2af144013a1b0c63ac6c5d76750` |
| **Ubuntu 24.04 LTS Cloud Image** (`ctrl`, `frr-r3`, `frr-r4`) | `release-20261213` | [ubuntu-24.04-server-cloudimg-amd64.img](https://cloud-images.ubuntu.com/releases/24.04/release-20261213/ubuntu-24.04-server-cloudimg-amd64.img)<br>SHA-256: `ce8aacfc51dca2628edf87901336f21d0443bb9961d8523e727f33d76c2c77e2` |
| **FRRouting (`frr-r3`, `frr-r4`)** | `frr=8.4.4-1.1ubuntu6.8` (`frr-pythontools=8.4.4-1.1ubuntu6.8`) | Official Ubuntu 24.04 `apt` repository |
| **Open vSwitch (`ovs-sw1`)** | `gns3/openvswitch:latest` | Digest: `gns3/openvswitch@sha256:e06fc817d0030753014aee0399ca229adfa56bbe477cc4081a5f42cbb003112d` |
| **Local LLM (Operator-Managed)** | `qwen4-35b-a3b` (`unsloth/Qwen4-35B-A3B-GGUF`, quant `UD-IQ2_XS`, `llama.cpp` `llama-server`) | OpenAI-compatible API configured via local `.env` (see [`.env.example`](.env.example) and [`RECIPE-LLM.md`](RECIPE-LLM.md)) |
| **Control Node Python (`ctrl`)** | Python `3.12.3` | `nornir==3.5.0`, `nornir_napalm==0.5.0`, `napalm==5.0.0`, `napalm-vyos==0.2.1`, `netmiko==4.5.0`, `paramiko==3.5.1`, `python-dotenv==1.0.1`, `PyYAML==6.0.2`, `requests==2.32.3`, `setuptools==75.8.2` |

> **Note on Ubuntu-FRR images**: Existing `gp-lab-ubuntu-frr.qcow2` and `gp-lab-ubuntu-frr-r2.qcow2` files in `~/GNS3/images/QEMU` were inspected strictly read-only via a temporary copy-on-write overlay without modifying those files. Because their login credentials were unknown, those base images were left completely untouched and `frr-r3`/`frr-r4` were built cleanly from the verified official Ubuntu 24.04 cloud image (`release-20261213`) + cloud-init NoCloud seeds + official Ubuntu `apt install frr`.
>
> **Note on `setuptools==75.8.2` & `napalm-vyos==0.2.1`**: `napalm-vyos==0.2.1` is the latest release on PyPI, and `setuptools==75.8.2` is pinned explicitly because `setuptools>=82` removed `pkg_resources` which `napalm==5.0.0` imports on startup.

---

## How to Build & Run

### 1. Build and Boot the GNS3 Topology (Inside `demo-lab`)

```bash
sudo apt-get update && sudo apt-get install -y cloud-image-utils
docker pull gns3/openvswitch:latest

# Download & SHA-256 verify VyOS 2026.12.15-0019-rolling ISO
./topology/download_vyos.sh

# Install VyOS to a clean 4 GiB qcow2 base image (serial console + SSH enabled)
python3 ./topology/install_vyos.py

# Download & SHA-256 verify Ubuntu 24.04 cloud image and build ctrl + FRR base images
./topology/build_ubuntu_frr_base.sh

# Create GNS3 project nornir-napalm-copilot, wire 11 links, start all 7 nodes, bootstrap VyOS mgmt IPs
python3 ./topology/build_gns3.py
```

### 2. Provision `ctrl` Python Environment & `.env`

Copy `.env.example` to `~/copilot-lab/.env`, fill in your `LLM_BASE_URL`, `LLM_API_KEY`, and `LLM_MODEL=qwen4-35b-a3b`, and secure it with mode `600` (never commit `.env` or echo its contents):

```bash
CTRL_IP="<ctrl-nat-ip>"
scp ~/copilot-lab/.env netops@${CTRL_IP}:~/copilot-lab/.env
ssh netops@${CTRL_IP} "chmod 600 ~/copilot-lab/.env"
scp -r copilot devices demo netops@${CTRL_IP}:~/copilot-lab/
ssh netops@${CTRL_IP} "python3 -m venv ~/copilot-lab/.venv && ~/copilot-lab/.venv/bin/pip install --upgrade pip && ~/copilot-lab/.venv/bin/pip install -r ~/copilot-lab/copilot/requirements.txt"
```

### 3. Apply Baseline Router Configs & Verify NAPALM (Inside `ctrl`)

```bash
cd ~/copilot-lab
.venv/bin/python3 devices/apply_configs.py
.venv/bin/python3 devices/check_napalm.py
.venv/bin/python3 copilot/copilot.py --health-check
```

### 4. Run the AI Change Copilot on Any Ticket (Inside `ctrl`)

```bash
.venv/bin/python3 copilot/copilot.py --ticket copilot/tickets/ticket1_bgp_add.txt
.venv/bin/python3 copilot/copilot.py --ticket copilot/tickets/ticket2_risky.txt
.venv/bin/python3 copilot/copilot.py --ticket copilot/tickets/ticket3_rollback.txt
```

---

## What We Observed (Live End-to-End Runs)

All results below were recorded live on `2026-12-16` UTC against the running GNS3 topology (`evidence/` and `tests/raw_outputs/`). Full verbatim prompts and `qwen4-35b-a3b` responses are in [`prompts/PROMPTS.md`](prompts/PROMPTS.md).

| Stage | Target | LLM Draft Latency | Review Verdict & Latency | Final Outcome | Evidence File |
| :--- | :--- | :---: | :---: | :--- | :--- |
| **GNS3 & Versions** | 7 nodes, `ctrl` | — | — | **PASS** (GNS3 `2.2.63`, Python `3.12.3`, `.env` `600`, LLM HTTP `200` in `0.237s`) | [`evidence/00_versions_and_topology.txt`](evidence/00_versions_and_topology.txt) |
| **Baseline** | `vyos-r1`, `vyos-r2`, `frr-r3`, `frr-r4` | — | — | **PASS** (OSPF `Full/-`, baseline eBGP `Established`, `check_napalm.py` PASS) | [`evidence/01_baseline_bgp_ospf_napalm.txt`](evidence/01_baseline_bgp_ospf_napalm.txt) |
| **Ticket 1 (`CR-2026-101`)** | `vyos-r1` | `7.586s` (Attempt 1 valid) | `SAFE` (`5.666s`) | **PASS — `COMMITTED_AND_VERIFIED`**: `10.14.0.2` Established (`3` prefixes received), `203.0.113.0/24` installed via `eth3`, pings `0%` loss (`4.257ms`) | [`evidence/02_ticket1_good_bgp_add.txt`](evidence/02_ticket1_good_bgp_add.txt) |
| **Ticket 2 (`CR-2026-102`)** | `vyos-r1` | `6.590s` (Attempt 1 valid) | `RISKY` (`5.855s`) | **PASS — `ABORTED_BY_HUMAN`**: Real diff exposed `+ disable` on `eth0` and deletion of active peer `10.13.0.2`; rejected & discarded; `eth0` stayed `u/u` and `10.13.0.2` stayed Established without flapping | [`evidence/03_ticket2_risky_caught.txt`](evidence/03_ticket2_risky_caught.txt) |
| **Ticket 3 (`CR-2026-103`)** | `vyos-r2` | `9.006s` (Attempt 1 valid) | `SAFE` (`5.883s`) | **PASS — `ROLLED_BACK_AFTER_POSTCHECK_FAILURE`**: Purely additive diff passed review & committed, then failed Nornir post-checks (`10.23.0.2` DOWN after 7 polls, ping `198.51.100.1` 100% loss); automatic NAPALM `rollback()` restored `vyos-r2` (`10.24.0.2` UP, `10.23.0.2` gone) | [`evidence/04_ticket3_postcheck_rollback.txt`](evidence/04_ticket3_postcheck_rollback.txt) |
| **Baseline Reset** | `vyos-r1`, `vyos-r2` | — | — | **PASS**: `apply_configs.py` removed `10.14.0.2` on `vyos-r1` and reported `"No changes between working and active configurations."` on `vyos-r2` — independent confirmation that Ticket 3's NAPALM rollback was exact | [`evidence/05_baseline_reset_verification.txt`](evidence/05_baseline_reset_verification.txt) |

> **Honest Note on LLM Syntax Drafting**: With the VyOS rolling inventory context provided in `copilot/prompts.py`, `qwen4-35b-a3b` generated valid VyOS 1.5 `set`/`delete` syntax on Attempt 1 for all three tickets (0 syntax retries occurred in the live run). We also independently verified in [`devices/device_notes.md`](devices/device_notes.md) that feeding legacy VyOS 1.3 syntax (`set protocols bgp 65001 ...`) into `load_merge_candidate()` genuinely raises `MergeConfigException` (`Configuration path: protocols bgp [65001] is not valid / Set failed`), which feeds directly into the copilot's `STEP 3b` retry loop.

---

## Live Operator Demo Scripts (`demo/`)

Light-theme-friendly scripts runnable directly on `ctrl` inside `~/copilot-lab`. Every script prints each command cleanly before executing it; set `DEMO_PAUSE=1` to pause between sections:

| Script | Purpose |
| :--- | :--- |
| [`demo/00_check_lab.sh`](demo/00_check_lab.sh) | Check `ctrl` versions, `10.10.0.0/24` reachability, baseline OSPF/eBGP, read-only NAPALM getters, and redacted LLM health |
| [`demo/01_ticket1_bgp_add.sh`](demo/01_ticket1_bgp_add.sh) | Run Ticket 1 interactively (`y` at gate) -> commit -> verify live `10.14.0.2` eBGP session on `vyos-r1` and `frr-r4` |
| [`demo/02_ticket2_risky.sh`](demo/02_ticket2_risky.sh) | Run Ticket 2 interactively (`n` at gate) -> discard -> confirm `eth0` and `10.13.0.2` remained untouched |
| [`demo/03_ticket3_rollback.sh`](demo/03_ticket3_rollback.sh) | Run Ticket 3 interactively (`y` at gate) -> commit -> observe post-check failure & automatic NAPALM `rollback()` -> verify recovery |
| [`demo/04_reset_baseline.sh`](demo/04_reset_baseline.sh) | Cleanly reset `vyos-r1` and `vyos-r2` back to baseline for repeat runs |

---

## Honest Limits & Engineering Lessons

1. **Community `napalm-vyos==0.2.1` vs VyOS 1.5 Rolling**: Upstream `napalm-vyos==0.2.1` (2019) natively handles `get_facts()`, `load_merge_candidate()`, `compare_config()`, `discard_config()`, `commit_config()`, and `rollback()` once GNU Readline bracketed paste is disabled (`set enable-bracketed-paste off` in `/home/vyos/.inputrc`). However, we observed four real VyOS 1.5 incompatibilities during live testing — `show interfaces` added `MAC`/`VRF`/`MTU` columns, `show bgp summary` added a leading `IPv4 Unicast Summary:` header and extra columns, `ping()` breaks on 100% packet loss output without an RTT line, and upstream `rollback()` leaves Netmiko stuck in `[edit]` configure mode. Both `devices/check_napalm.py` and `copilot/napalm_ops.py` wrap these cleanly at runtime in a thin `VyOSDriver` subclass without modifying upstream site-packages.
2. **Why Post-Checks Still Matter When the Diff Looks `SAFE`**: Ticket 3 proves that an LLM risk reviewer looking only at a configuration diff cannot know whether a remote BGP peer is actually configured and ready. Deterministic Nornir post-checks (`get_bgp_neighbors`, `get_interfaces`, `ping`) paired with real NAPALM `rollback()` are what close the loop after commit.
3. **LLM Non-Determinism**: Even at `temperature=0.1`, a local quantized MoE model (`UD-IQ2_XS`) can phrase explanations differently across runs or occasionally emit legacy VyOS CLI syntax. Never skip the real `compare_config()` dry run or the human approval gate in production.
4. **Scope Boundaries**: Rollback in this lab operates per failing target device using VyOS's NAPALM backup snapshot (`/config/config.boot.napalm_backup`); multi-router atomic transactions across heterogeneous vendors require additional orchestration outside this single-lab demo.
