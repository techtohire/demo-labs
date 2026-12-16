# AI Network Assurance Gate for Real Routers (Robot Framework + Scrapli + Local LLM)


**Video:** [YouTube](https://youtu.be/W2hp3wjgm0Q)

**Before you run it:** copy `.env.example` to `.env` (mode 600) and point it at your own OpenAI-compatible endpoint serving a local model. Device credentials in this folder are the placeholder `ChangeMe-Lab-Passw0rd`; set `LAB_DEVICE_PASSWORD` (and `VYOS_LAB_PASSWORD` for the VyOS installer) and add your own SSH public key in place of `REPLACE_WITH_DEMO_LAB_SSH_PUBKEY` in the cloud-init `user-data` files. Upstream software (Robot Framework, Scrapli, VyOS, FRRouting, Open vSwitch, GNS3, Ubuntu cloud images) is linked, never vendored.

An end-to-end network change assurance pipeline running against **real routers** in GNS3 (`2x VyOS 1.5`, `1x Ubuntu/FRR`, `1x Open vSwitch`, `ci`, and `client1`). Plain-English operational intents in `docs/intents.md` are translated into Robot Framework test suites by a local LLM (`qwen4-35b-a3b`), constrained to a single custom Scrapli keyword library (`assurance/NetKeywords.py`), judged deterministically by a `libdoc` AST linter plus `robot --dryrun`, approved by a human operator before commit, and enforced automatically by a Git `post-receive` CI pipeline with auto-rollback and read-only LLM failure explanation.

> **Core design principle**: Deterministic tooling (`libdoc` + AST linter + `robot --dryrun` + live Scrapli assertions + Git rollback) is always the judge and executor. The local LLM drafts suites and explains `output.xml` failures in plain English — it never commits tests without human approval and never pushes router configurations itself.

---

## Lab Topology & Addressing

All nodes run live inside the Ubuntu 24.04 Hyper-V guest `demo-lab` under GNS3 `2.2.63` (KVM). Only RFC 1918 (`10.0.0.0/8`, `192.168.122.0/24`) and RFC 5737 (`198.51.100.0/24`) lab addresses and placeholder lab credentials (`ChangeMe-Lab-Passw0rd`) are used. No Python router simulators or fake config mocks are used anywhere.

```text
                       +------------------+
                       |       nat0       |
                       | 192.168.122.0/24 |
                       +--------+---------+
                                | eth0 (DHCP)
                       +--------+---------+
                       |        ci        |
                       |  Ubuntu 24.04    |
                       | Git Gate + Robot |
                       | Scrapli + Qwen   |
                       +--------+---------+
                                | eth1 (10.20.0.50/24)
                                | eth2
  +------------+ eth1  +--------+---------+  eth0  +-----------+  eth1    +------------+  eth1    +-----------+  eth1    +-----------+
  |  client1   +-------+     ovs-br1      +--------+  vyos-r1  +----------+  frr-core  +----------+  vyos-r2  +----------+  far-sw1  |
  | 10.20.0.10 |       | Open vSwitch L2  |        | 10.20.0.1 |10.12.0/30|  AS 65001  |10.23.0/30|  AS 65002 |198.51.100|  GNS3 L2  |
  |   /24      |       |   10.20.0.0/24   |        | lo .0.1   |   OSPF   | lo .0.2    |   eBGP   | lo .0.3   |   .1/24  | (carrier) |
  | (reachab.) |       |   bridge br0     |        | OSPF A0   |          | OSPF+eBGP  |          |           |          +-----------+
  +------------+       +------------------+        +-----------+          +------------+          +-----------+
```

### Node Inventory & Resource Budget

- **Configured QEMU RAM Budget**: `6,144 MB` (`6.0 GiB`) across 5 real VMs.
- **Observed Guest RAM Usage (`demo-lab`, all 8 GNS3 nodes running during E2E suite)**: `6.1 GiB` used / `9.5 GiB` available out of `15 GiB` total (`0 B` swap).

| Node | Role | OS / Appliance | vCPU | RAM | Interfaces & Lab IPs | Lab Credentials |
| :--- | :--- | :--- | :---: | :---: | :--- | :--- |
| `nat0` | Lab internet gateway | GNS3 built-in NAT (`virbr0`) | — | — | `192.168.122.1/24` | — |
| `ci` | Git bare repo gate, Robot, Scrapli, deployer/rollback | Ubuntu 24.04 Cloud | 2 | 2048 MB | `eth0` DHCP (`192.168.122.x`), `eth1` `10.20.0.50/24` | `netops` / `ChangeMe-Lab-Passw0rd` + SSH key |
| `ovs-br1` | Branch L2 switch | Open vSwitch Docker (`gns3/openvswitch`) | — | — | L2 bridge `br0` (`eth0`–`eth7`) | GNS3 Docker console |
| `vyos-r1` | Branch edge router (OSPF Area 0) | VyOS 1.5 Rolling | 2 | 1280 MB | `eth0` `10.20.0.1/24`, `eth1` `10.12.0.1/30`, `lo` `10.255.0.1/32` | `vyos` / `ChangeMe-Lab-Passw0rd` + SSH key |
| `frr-core` | Core router (OSPF Area 0 + eBGP AS 65001) | Ubuntu 24.04 + FRR | 1 | 768 MB | `eth0` `10.12.0.2/30`, `eth1` `10.23.0.1/30`, `lo` `10.255.0.2/32` | `netops` / `ChangeMe-Lab-Passw0rd` + SSH key |
| `vyos-r2` | Far-side router (eBGP AS 65002) | VyOS 1.5 Rolling | 1 | 1280 MB | `eth0` `10.23.0.2/30`, `eth1` `198.51.100.1/24`, `lo` `10.255.0.3/32` | `vyos` / `ChangeMe-Lab-Passw0rd` + SSH key |
| `far-sw1` | Far-side LAN L2 carrier switch | GNS3 built-in Ethernet switch | — | 0 MB | L2 only (keeps `vyos-r2 eth1` UP) | — |
| `client1` | Branch client host (reachability) | Ubuntu 24.04 Cloud | 1 | 768 MB | `eth0` `10.20.0.10/24`, gw `10.20.0.1` | `netops` / `ChangeMe-Lab-Passw0rd` + SSH key |

Full addressing, cabling, and deterministic MAC details live in [topology/addressing.md](topology/addressing.md).

---

## Pinned Versions & Upstream Links

No upstream repositories, binaries, or VM images are vendored in this repository. All artifacts are downloaded from official upstream sources and verified against pinned hashes (see [topology/versions.md](topology/versions.md) and [ci/requirements.txt](ci/requirements.txt)):

| Component | Pinned Version / Tag | Verification / Upstream Link |
| :--- | :--- | :--- |
| **VyOS Rolling Nightly** (`vyos-r1`, `vyos-r2`) | `2026.12.15-0019-rolling` (`Linux 6.18.68-1-vyos`) | ISO SHA-256: `a3f29f4559ec2a443f370cacefa5d0037534b2af144013a1b0c63ac6c5d76750` — [VyOS Nightly Release](https://github.com/vyos/vyos-nightly-build/releases/tag/2026.12.15-0019-rolling) |
| **Ubuntu 24.04 LTS Cloud Image** (`ci`, `frr-core`, `client1`) | `release-20261213` (`Linux 6.8.0-155-generic`) | Image SHA-256: `ce8aacfc51dca2628edf87901336f21d0443bb9961d8523e727f33d76c2c77e2` — [Ubuntu Cloud Images](https://cloud-images.ubuntu.com/releases/24.04/release-20261213/) |
| **FRRouting** (`frr-core`) | `8.4.4-1.1ubuntu6.8` (`frr`, `frr-pythontools`) | Official Ubuntu 24.04 apt repository — [FRRouting](https://frrouting.org/) |
| **Open vSwitch Appliance** (`ovs-br1`) | `gns3/openvswitch:latest` | Digest: `gns3/openvswitch@sha256:e06fc817d0030753014aee0399ca229adfa56bbe477cc4081a5f42cbb003112d` — [Docker Hub](https://hub.docker.com/r/gns3/openvswitch) |
| **GNS3 Server** (`demo-lab`) | `2.2.63` | [GNS3](https://www.gns3.com/) |
| **Robot Framework** | `robotframework==7.5.1` | [Robot Framework](https://robotframework.org/) |
| **Scrapli + Community** | `scrapli==2025.1.30`, `scrapli-community==2025.1.30` | [Scrapli](https://github.com/carlmontanari/scrapli) / [scrapli-community](https://github.com/scrapli/scrapli_community) |
| **Python Dependencies** (`ci` venv, Python 3.12) | `paramiko==5.1.0`, `PyYAML==6.0.5`, `requests==2.34.2` | [ci/requirements.txt](ci/requirements.txt) |
| **Local LLM** | `qwen4-35b-a3b` (`enable_thinking: false`) | Operator-hosted OpenAI-compatible `/v1` API configured via `.env` (mode `600`, never committed) |

---

## Repository Structure

```text
.
├── .env.example                 # Placeholder LLM API config (copy to .env, chmod 600)
├── docs/intents.md              # Plain-English network assurance intents (23 checks)
├── topology/                    # VyOS/Ubuntu image builders, GNS3 wiring, cloud-init, versions
├── devices/                     # Baseline configs, good/broken/fixed change sets, deploy & rollback
├── assurance/                   # NetKeywords.py (Scrapli), libdoc linter, suitegen, explainer, suites/
├── ci/                          # Pinned venv requirements, bare Git repo setup, post-receive pipeline
├── demo/                        # Light-theme step-by-step operator scripts (00_common.sh .. 06_*.sh)
├── tests/                       # Live E2E verification harness and OBSERVED_RESULTS.md
└── evidence/                    # Redacted artifacts from the live E2E run (INDEX.md + 01..06/)
```

---

## How to Run End-to-End (Inside `demo-lab`)

1. **Configure the local LLM endpoint (never commit `.env`):**
   ```bash
   cp .env.example ~/rf-lab/.env
   chmod 600 ~/rf-lab/.env
   # Edit ~/rf-lab/.env with LLM_BASE_URL (ending in /v1), LLM_API_KEY, and LLM_MODEL=qwen4-35b-a3b
   ```

2. **Build the real GNS3 topology and base images:**
   ```bash
   cd ~/rf-lab
   ./topology/download_vyos.sh
   python3 ./topology/install_vyos.py
   ./topology/build_ubuntu_images.sh
   python3 ./topology/build_gns3.py
   ```

3. **Install the pinned Python venv on `ci`, push baseline configs, and seed the CI bare repo:**
   ```bash
   CI_IP="$(cat ~/rf-lab/ci_ip.txt)"
   ssh "netops@${CI_IP}" "/home/netops/rf-lab/ci/install_venv.sh"
   ssh "netops@${CI_IP}" "/home/netops/rf-lab/.venv/bin/python /home/netops/rf-lab/devices/deploy.py --config-dir /home/netops/rf-lab/devices/baseline"
   ssh "netops@${CI_IP}" "/home/netops/rf-lab/ci/setup_ci_repo.sh --force"
   ```

4. **Run the interactive operator demo scripts (light theme, echoes every command):**
   ```bash
   ./demo/01_topology_and_intents.sh   # GNS3 nodes, live OSPF/BGP/SSH, intents.md, libdoc catalog
   ./demo/02_suitegen_and_linter.sh    # Negative linter checks + live suitegen with [y/N] approval gate
   ./demo/03_baseline_robot.sh         # Baseline Robot run (23/23 PASS) + light-theme HTML reports
   ./demo/04_push_good_change.sh       # Push GOOD change -> 23/23 PASS + PfxRcd=3 + 10.255.0.33/32
   ./demo/05_push_broken_change.sh     # Push BROKEN change -> 13 FAIL -> LLM explain -> auto-rollback -> 23/23 PASS
   ./demo/06_push_fixed_and_rollback.sh # Push FIXED change (23/23 PASS) + manual baseline rollback + clean reset
   ```

---

## What We Actually Observed (Live E2E Results)

All numbers below come directly from the live E2E run on `2026-12-16` (`13:00:09Z`–`13:14:00Z`), documented in [tests/OBSERVED_RESULTS.md](tests/OBSERVED_RESULTS.md) and archived in [evidence/INDEX.md](evidence/INDEX.md):

| Stage | Observed Result | Verified Details |
| :--- | :--- | :--- |
| **Linter Negative Checks (Test 1A)** | **5/5 defective suites rejected** | Caught `invented_keyword`, `wrong_arg_count`, `invalid_library`, `invalid_device` (`vyos-r99`, which `robot --dryrun` alone exits `0` on), and unrecognized section + empty test case. Committed `assurance/suites/` passed (`3` suites, `23` tests, `rc=0`). |
| **Unguided LLM Probe (Test 1B)** | **REJECTED — 59 defects caught** | `qwen4-35b-a3b` without `NetKeywords.py` libdoc ran `66.44s` (`1034` prompt / `2400` completion tokens, `finish_reason=length`). Tooling caught `9` AST linter defects + `50` `robot --dryrun` errors (`dryrun_rc=3`). |
| **Libdoc-Guided `suitegen.py` (Test 1C)** | **PASS — 0 defects, approval gate verified** | Reject (`n`): `27.79s`, `1` round, `rc=2`, `0` files written (`DECLINED`). Approve (`y`): `27.68s`, `1` round, `rc=0`, `3` suites / `23` tests written (`APPROVED`), `0` errors. Production run (`suitegen_log.json`): `36.78s`, `1916` prompt / `1090` completion tokens, `0` errors. |
| **Baseline Robot Run (Test 2)** | **`23/23 PASS`** | `01_routing` `14/14`, `02_reachability` `6/6`, `03_management` `3/3`. |
| **CI Push #1 — `GOOD` (Test 3)** | **`status=PASS` (`23/23 PASS`)** | `c57a225a -> c7fc379b`. Pre `23/23`, deploy `3` routers, post `23/23`. Live `frr-core` showed `PfxRcd=3` and `Description: eBGP peer to vyos-r2 AS65002`; `vyos-r1` installed `10.255.0.33/32` via OSPF (`* 10.12.0.2, via eth1`). |
| **CI Push #2 — `BROKEN` (Test 4)** | **`status=ROLLED_BACK` -> `23/23 PASS`** | `c7fc379b -> 5a3288a2` added `vyos-r2` firewall rules 5 & 6 dropping TCP 179 before rule 10. Pre `23/23` -> post **`10 passed, 13 failed`** (`rc=13`) -> `qwen4-35b-a3b` explained `output.xml` + `change.diff` in `42.23s` (`5555` prompt / `953` completion tokens) -> auto-rollback to `c7fc379b` -> recovery **`23/23 PASS`** (`last_good_rev` preserved at `c7fc379b`). |
| **CI Push #3 — `FIXED` (Test 5)** | **`status=PASS` (`23/23 PASS`)** | `5a3288a2 -> 8176b19a` (normal fast-forward, no force-push) removed rules 5 & 6 while retaining rule 20 and the `GOOD` BGP changes. Pre `23/23`, post **`23/23 PASS`**, `last_good_rev` updated to `8176b19a`. |
| **Manual Rollback & Reset (Test 6)** | **`23/23 PASS`, baseline restored** | `devices/rollback.py --target baseline` restored `frr-core PfxRcd=2` (`Desc: N/A`) and removed `10.255.0.33/32` from `vyos-r1` (`% Network not in table`). Re-seeded clean CI `main` (`35aff6d0`); GNS3 `8/8` nodes started; `6.1 GiB / 15 GiB` RAM used. |

---

## Recorded video run

The table above comes from the build-time end-to-end verification. During the video recording the same six demo scripts were run again, live:

| Step | Observed in the recording |
| :--- | :--- |
| Linter + `robot --dryrun` on 3 defective suites | 3/3 rejected; the unknown device `vyos-r99` was caught only by the linter (`robot --dryrun` returned 0) |
| Libdoc-guided suite generation | Round 1 PASS, 3 suites / 23 tests, 35.4 s, 0 mistakes, approved at the `[y/N]` gate |
| Baseline Robot run | 23/23 PASS |
| Push 1 GOOD | PASS; frr-core PfxRcd 2 -> 3; `10.255.0.33/32` on vyos-r1 |
| Push 2 BROKEN (vyos-r2 input rules 5 and 6 drop TCP/179) | 10 passed / 13 failed -> LLM explanation in 30.7 s (named rules 5 and 6) -> auto-rollback -> 23/23 PASS |
| Push 3 FIXED | 23/23 PASS (normal fast-forward, no force-push) |
| Manual rollback to baseline | 23/23 PASS; PfxRcd 2; `10.255.0.33/32` gone |

Note: `git push` of the broken change still returns 0, because a `post-receive` hook runs after git accepted the commit. It protects the routers by rolling them back; the broken commit stays in the repository history and the fix is pushed as a new commit.

---

## Honest Model Evaluation (`qwen4-35b-a3b`)

- **What `qwen4-35b-a3b` got right**:
  - When grounded with the `libdoc` keyword catalog and valid inventory device list, it generated all 3 Robot Framework suites covering all 23 intents in a single round (`27.68s`–`36.78s`, `1090` completion tokens) with zero syntax, keyword, argument, or device errors.
  - On the broken push (`10/23` pass, `13` fail), it analyzed `output.xml` and `change.diff` in `42.23s`, grouped all 13 failing tests into the 6 broken intent categories, pinpointed `vyos-r2` input firewall rules 5 and 6 dropping TCP port 179 before rule 10, correctly ignored the comment-only `vyos-r1` diff, explicitly noted it applies no automated changes, and proposed the exact VyOS `delete firewall ipv4 input filter rule 5` and `rule 6` commands.
- **What `qwen4-35b-a3b` got wrong**:
  - **Without `libdoc` guardrails (Test 1B)**: It hallucinated four disallowed libraries (`SSHLibrary` — not even installed, `String`, `Collections`, `OperatingSystem`), failed to import `../NetKeywords.py`, wrote ~160 lines of custom `*** Keywords ***` shell-scraping wrappers using deprecated Robot 6 `[Return]` syntax, invented `Wait For OSPF Neighbor Full`, passed wrong argument counts to `Execute Command` (`3` vs `1`), exhausted the `2400`-token cap mid-file, and truncated after 3 test cases (leaving 20 of 23 intents uncovered). Deterministic tooling caught all **59 defects** immediately.
  - **Minor diff-context nuance in `explainer.py` (Test 4)**: In its closing paragraph, the model credited firewall **rule 10** (`state established/related`) for allowing BGP sessions after deleting rules 5 and 6. In reality, rule 10 allows established/related return packets while **rule 20** (just below the unified diff hunk context) explicitly allows new inbound TCP/179 from `10.23.0.1`. This is a concrete reminder that an LLM only sees what is in its prompt context and must remain advisory-only.

---

## Limits & Safety Guardrails

- **Lab-only scope**: All addresses are RFC 1918 / RFC 5737 and all passwords are lab placeholders (`ChangeMe-Lab-Passw0rd`). Never target production or third-party networks.
- **Advisory-only LLM & human approval gate**: `assurance/suitegen.py` requires explicit interactive `[y/N]: ` confirmation before writing suites, and `assurance/explainer.py` has no device credentials or write path.
- **Secret redaction**: `.env` is stored with mode `600` outside Git; `assurance/llm_client.py` and `ci/pipeline.py` scrub `LLM_BASE_URL`, its netloc/hostname, and `LLM_API_KEY` from all logs and JSON outputs.
- **Inference latency**: Observed `qwen4-35b-a3b` calls took `27.7s`–`66.4s` (timeouts configured at `240s` with retry/backoff, `chat_template_kwargs: {"enable_thinking": false}`). Prompts are kept compact so CI failures explain within one minute.
- **Scrapli + Paramiko + Ed25519 transport note**: `assurance/NetKeywords.py` uses `scrapli==2025.1.30` (`scrapli-community==2025.1.30`) with the `paramiko==5.1.0` transport so Robot runs reliably inside non-interactive Git hooks without a controlling PTY. `NetKeywords.py` attempts Ed25519 private-key authentication first and automatically falls back to lab password authentication if Paramiko rejects a key format, caching that decision per session.
- **Management-plane survivability**: Floating static return routes (AD 200) and management-only SSH bindings ensure `ci` retains SSH reachability to `vyos-r2` during an eBGP outage so automated rollback succeeds cleanly.
