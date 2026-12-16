# AI-Assisted Policy-as-Code Compliance Gate for Real Routers (OPA + Conftest + Qwen)


**Video:** [YouTube](https://youtu.be/5PrrLhUUsHk)

**Before you run it:** copy `.env.example` to `.env` (mode 600) and point it at your own OpenAI-compatible endpoint serving a local model. Device credentials in this folder are the placeholder `ChangeMe-Lab-Passw0rd`; set `LAB_DEVICE_PASSWORD` (and `VYOS_LAB_PASSWORD` for the VyOS installer) and add your own SSH public key to the cloud-init `user-data` files. Upstream software (Open Policy Agent, Conftest, VyOS, FRRouting, Open vSwitch, GNS3, Ubuntu cloud images) is linked, never vendored.

A live, end-to-end Network Operations (NetOps) Policy-as-Code lab running on **real routers** inside GNS3 (`2.2.63`) on Ubuntu 24.04 (`demo-lab`). A plain-English network security baseline (`docs/baseline.md`) is turned into Open Policy Agent (OPA) Rego v1 policies and unit tests by a local OpenAI-compatible LLM (`qwen4-35b-a3b`) with **OPA itself acting as the deterministic judge** (`opa fmt --diff`, `opa check`, `opa test -v`). Live configurations are exported over SSH from real **VyOS 1.5 rolling** and **Ubuntu FRR 8.4.4** routers into normalized JSON, evaluated by **Conftest**, explained in plain English with validated remediation proposals by the LLM, and enforced by a **Git `pre-receive` compliance gate** before approved changes are deployed over SSH, verified against live OSPF/BGP/client reachability, and proved compliant with a fresh export and rollback test.

> **Key takeaway:** Never let an LLM push configuration changes directly to routers. Keep **OPA + Conftest** as the deterministic policy judge, validate proposed router CLI commands, keep humans at the approval gates, and enforce every change through Git CI/CD.

---

## Lab Topology & Addressing

All addresses use RFC 1918 private space (`10.0.0.0/8`, `192.168.122.0/24`) and RFC 5737 documentation space (`198.51.100.0/24`). Placeholder lab credentials only.

```text
                       +------------------+
                       |       nat0       |
                       | 192.168.122.0/24 |
                       +--------+---------+
                                | eth0 (DHCP)
                       +--------+---------+
                       |        ci        |
                       |  Ubuntu 24.04    |
                       | Git Gate + OPA + |
                       | Conftest + Qwen  |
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

### Node Inventory

| Node | Role | OS / Image | vCPU / RAM | Lab Interfaces & IPs |
| :--- | :--- | :--- | :---: | :--- |
| `ci` | Git bare repo gate (`/srv/git/netops.git`), OPA, Conftest, exporter/deployer, rsyslog collector | Ubuntu 24.04 Cloud | 2 / 2048 MB | `eth0` `192.168.122.66/24` (DHCP via `nat0`), `eth1` `10.20.0.50/24` |
| `vyos-r1` | Branch edge router (OSPF Area 0) | VyOS 1.5 Rolling (`2026.12.15-0019-rolling`) | 2 / 1280 MB | `eth0` `10.20.0.1/24`, `eth1` `10.12.0.1/30`, `lo` `10.255.0.1/32` |
| `frr-core` | Core router (OSPF Area 0 + eBGP AS `65001`) | Ubuntu 24.04 + FRR `8.4.4` | 1 / 768 MB | `eth0` `10.12.0.2/30`, `eth1` `10.23.0.1/30`, `lo` `10.255.0.2/32` |
| `vyos-r2` | Far-side edge router (eBGP AS `65002`) | VyOS 1.5 Rolling (`2026.12.15-0019-rolling`) | 1 / 1280 MB | `eth0` `10.23.0.2/30`, `eth1` `198.51.100.1/24`, `lo` `10.255.0.3/32` |
| `client1` | Branch host for end-to-end ping checks | Ubuntu 24.04 Cloud | 1 / 768 MB | `eth0` `10.20.0.10/24`, default gw `10.20.0.1` |
| `ovs-br1` | Branch L2 switch (`br0`) | `gns3/openvswitch:latest` | Docker | `eth0` (`vyos-r1`), `eth1` (`client1`), `eth2` (`ci`) |
| `far-sw1` | Far-side L2 switch (keeps `vyos-r2 eth1` UP) | GNS3 built-in Ethernet switch | 0 MB | `eth0` (`vyos-r2 eth1`) |
| `nat0` | Lab internet gateway | GNS3 built-in NAT (`virbr0`) | — | `192.168.122.1/24` |

Total allocated QEMU RAM is **6,144 MB** (`6.1 GiB` used / `9.5 GiB` available inside the 15 GiB `demo-lab` guest vee em, `0 B` swap).

---

## Pinned Versions, SHA-256 Checksums & Upstream Links

No upstream repositories, binaries, or VM images are vendored in this lab folder. Every dependency is pinned to an exact observed build:

| Component | Pinned Version / Tag | Upstream Link | Verified SHA-256 / Digest |
| :--- | :--- | :--- | :--- |
| **VyOS Rolling** (`vyos-r1`, `vyos-r2`) | `2026.12.15-0019-rolling` (`Linux 6.18.68-1-vyos`) | [vyos-nightly-build release](https://github.com/vyos/vyos-nightly-build/releases/download/2026.12.15-0019-rolling/vyos-2026.12.15-0019-rolling-generic-amd64.iso) | `a3f29f4559ec2a443f370cacefa5d0037534b2af144013a1b0c63ac6c5d76750` |
| **Ubuntu 24.04 LTS Cloud** (`ci`, `frr-core`, `client1`) | `release-20261213` (`Linux 6.8.0-155-generic`) | [Ubuntu Cloud Images 24.04](https://cloud-images.ubuntu.com/releases/24.04/release-20261213/ubuntu-24.04-server-cloudimg-amd64.img) | `ce8aacfc51dca2628edf87901336f21d0443bb9961d8523e727f33d76c2c77e2` |
| **FRRouting (`frr-core`)** | `frr=8.4.4-1.1ubuntu6.8`, `frr-pythontools=8.4.4-1.1ubuntu6.8` | [FRRouting](https://frrouting.org/) (Ubuntu 24.04 apt) | Installed via official Ubuntu 24.04 apt repository |
| **Open vSwitch Appliance (`ovs-br1`)** | `gns3/openvswitch:latest` | [Docker Hub `gns3/openvswitch`](https://hub.docker.com/r/gns3/openvswitch) | `sha256:e06fc817d0030753014aee0399ca229adfa56bbe477cc4081a5f42cbb003112d` |
| **Open Policy Agent (OPA)** | `v1.23.2` (Rego `v1`, Go `go1.27.5`) | [OPA `v1.23.2` release](https://github.com/open-policy-agent/opa/releases/download/v1.23.2/opa_linux_amd64_static) | `287fd4055e516c612d6beaf04d29413cdea2c3bcbac57d8e0b385f83ec025c5b` |
| **Conftest** | `v0.71.1` (embedded OPA `1.21.1`) | [Conftest `v0.71.1` release](https://github.com/open-policy-agent/conftest/releases/download/v0.71.1/conftest_0.71.1_Linux_x86_64.tar.gz) | Archive: `c3f6b2a753bd56e377a1e51a95ae3e057f926f2e9139f7d5b5dfbbaf810f7985`<br>Binary: `3a86abbf1564b4d15c228792d469dafac70abd5c7c7fb7c36fdba299832b1ef1` |
| **rsyslog (`ci`)** | `8.2312.0-3ubuntu9.7` (`imudp` UDP/514) | [rsyslog](https://www.rsyslog.com/) (Ubuntu 24.04 apt) | Listening on `0.0.0.0:514` & `[::]:514` -> `/var/log/network-devices.log` |
| **GNS3 Server & Docker (`demo-lab`)** | GNS3 `2.2.63`, Docker `29.10.1` | [GNS3](https://www.gns3.com/) | Pre-installed on `demo-lab` (`Ubuntu 24.04.5 LTS`) |
| **Local LLM** | `qwen4-35b-a3b` | OpenAI-compatible `/v1/chat/completions` | Configured in `.env` (`mode 600`, `enable_thinking: false`) |

Full checksums and baked package tables are recorded in [topology/versions.md](topology/versions.md) and [ci/versions_ci.md](ci/versions_ci.md).

---

## Recorded video run (2026-12-16)

- **Live policy generation on camera did not converge:** all 5 rounds failed OPA (round 1 `rego_parse_error`; rounds 2-5 `rego_compile_error` such as "cannot assign to ref" and unsafe variables in the generated test file). Nothing was written to `policy/`; the full log is in [evidence/08_live_policygen_failed_recording.json](evidence/08_live_policygen_failed_recording.json).
- The rest of the recording used the build-time policy already in `policy/` (converged in 3 rounds, `opa test` 26/26). Treat model-generated Rego as a draft: keep the last policy that passed OPA under version control.
- Recorded outcomes matched the evidence: Conftest baseline 20 failures / 57 tests, CI gate rejected the partial fix with 5 failures, compliant push 57/57 then deployed and re-verified live, rollback restored the 20 baseline failures.

## Repository Structure

```text
.
├── .env.example                 # Placeholder LLM_BASE_URL / LLM_API_KEY / LLM_MODEL (never commit .env)
├── docs/baseline.md             # Plain-English 6-control network security baseline
├── topology/                    # VyOS/Ubuntu image builders, GNS3 topology builder, cloud-init seeds
├── devices/                     # SSH live exporter, normalizer, deployer, rollback, baseline/candidate/compliant configs
├── policy/                      # llm_client.py, policygen.py, audit.py, generated router_baseline*.rego, logs & reports
├── ci/                          # OPA/Conftest installer, bare Git repo setup, pre-receive & post-receive hooks, post_checks.py
├── demo/                        # Light-theme camera-ready step-by-step scripts (01..06)
├── evidence/                    # Sanitized observed outputs from live runs
└── tests/                       # Automated end-to-end verification suite and observed run log
```

---

## How to Run the Lab

### 1. Prepare `.env` (Never Commit)

Copy `.env.example` to `.env`, set `LLM_BASE_URL`, `LLM_API_KEY`, and `LLM_MODEL=qwen4-35b-a3b`, and lock permissions to `600`:

```bash
cp .env.example .env
chmod 600 .env
```

All Python scripts (`policy/llm_client.py`) load `.env`, send `"chat_template_kwargs": {"enable_thinking": false}`, stream responses over SSE, retry transient errors with exponential backoff, and redact the URL and API key from every output and log file.

### 2. Build Topology & Install CI Tools (Inside `demo-lab`)

See [topology/runbook_section.md](topology/runbook_section.md) for the full image build (`download_vyos.sh`, `install_vyos.py`, `build_ubuntu_images.sh`, `build_gns3.py`). Once the GNS3 project `opa-conftest-qwen` is running and `.env` + SSH keys are copied onto `ci`:

```bash
# On ci (/home/netops/opa-lab):
./ci/install_opa_conftest.sh
python3 devices/push_configs.py --target baseline
./ci/setup_ci_repo.sh --force
```

### 3. Run the Step-by-Step Workflow (On `ci`, Light Terminal Theme)

| Step | Script | What It Does |
| :---: | :--- | :--- |
| 01 | `./demo/01_topology_and_export.sh` | Shows topology/nodes and exports live running configs over SSH from `vyos-r1`, `frr-core`, `vyos-r2` to `configs/live/*.json`. |
| 02 | `./demo/02_policygen_and_opa.sh` | Displays `docs/baseline.md`, runs `policy/policygen.py` (`opa fmt`, `opa check`, `opa test -v` feedback loop), and pauses at the human approval gate before writing `policy/*.rego`. (Pass `--existing` to verify already-generated policies.) |
| 03 | `./demo/03_conftest_audit_ai_fix.sh` | Runs `conftest test` on live baseline JSON (`20` violations) and `policy/audit.py` for plain-English explanations and validated remediation commands (audit-only). |
| 04 | `./demo/04_ci_gate_reject.sh` | Commits `devices/noncompliant_candidate` in `/home/netops/netops-work` and runs `git push origin main` -> `[CI GATE REJECTED]` by `pre-receive` hook; resets local commit. |
| 05 | `./demo/05_ci_gate_accept_deploy.sh` | Prompts human approval gate, pushes `devices/compliant` -> `[CI GATE PASSED]`, live SSH deploy, `post_checks.py` (`8/8` OSPF/BGP/pings), fresh live export + `conftest test` (`57/57` PASS), and live remote syslog lines in `/var/log/network-devices.log`. |
| 06 | `./demo/06_rollback.sh` | Runs `python3 devices/rollback.py --target baseline`, verifies OSPF/BGP/pings remain `8/8` UP, and re-exports + runs Conftest to prove baseline restoration. |

### Emergency / Direct Rollback Command

```bash
python3 /home/netops/opa-lab/devices/rollback.py --target baseline
python3 /home/netops/opa-lab/ci/post_checks.py
```

---

## Observed Results (Live Run)

### 1. AI Policy Generation (`policy/policygen.py`, OPA `1.23.2` as the Judge)

`qwen4-35b-a3b` needed **3 rounds** (`299.79s` total, `29,438` total tokens) to turn `docs/baseline.md` and the three live router JSON exports into clean Rego v1 policies passing all three OPA checks. Every mistake was caught automatically by OPA before any file was written:

| Round | Latency | Tokens (in / out) | `opa fmt --diff` | `opa check` | `opa test -v` | What OPA Caught |
| :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| 1 | `94.24s` | `6,084` (`2,389` / `3,695`) | FAIL (exit 2) | FAIL (exit 1) | FAIL (`0`) | `illegal negation of 'some'` (`not some rule in input.firewall.wan_input_rules`) and `unexpected with keyword` (`count(deny with input as default_compliant_edge) == 0`). |
| 2 | `104.72s` | `12,873` (`9,170` / `3,703`) | **PASS** | FAIL (exit 1) | FAIL (`0`) | Fixed both Round 1 parse errors and formatting, but hallucinated `merge_objects(...)` 10+ times (`rego_type_error: undefined function merge_objects`). |
| 3 | `100.83s` | `10,481` (`6,778` / `3,703`) | **PASS** | **PASS** | **PASS (26/26)** | Replaced `merge_objects` with standard `object.union`. Produced `141` lines (`19` deny rules) in `router_baseline.rego` and `217` lines (`26` unit tests) in `router_baseline_test.rego`. |

### 2. Conftest Live Baseline Audit & AI Explanations (`policy/audit.py`)

Evaluating the freshly exported baseline JSON from the three real routers (`vyos-r1.json` `992 B`, `frr-core.json` `938 B`, `vyos-r2.json` `1,131 B`) with Conftest `0.71.1` reported **57 tests, 37 passed, 0 warnings, 20 failures** (`vyos-r1`: `6`, `frr-core`: `7`, `vyos-r2`: `7`). In the final end-to-end run (`tests/observed_run.log`), `qwen4-35b-a3b` explained all **20/20 violations** (`applied_changes: false`) with valid JSON and `0` `BLOCKED` dangerous commands, while the CLI validator caught **4 syntax warnings** and **4 operational warnings** (`OK=22, BLOCKED=0, SYNTAX_WARNING=4, OPERATIONAL_WARNING=4`):

| Device | Platform | Role | Baseline Violations | LLM Latency / Tokens | Validator Flags (`OK` / `BLOCKED` / `SYNTAX` / `OPS`) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `vyos-r1` | `vyos` | `branch-edge` | `6` | `33.17s` / `2,851` | `7` / `0` / `2` / `1` |
| `frr-core` | `frr` | `core` | `7` | `47.29s` / `3,496` | `10` / `0` / `1` / `2` |
| `vyos-r2` | `vyos` | `far-edge` | `7` | `39.22s` / `3,209` | `5` / `0` / `1` / `1` |

### 3. Honest Assessment: What `qwen4-35b-a3b` Got Right vs. Wrong

| Stage | What the Model Got Right | What the Model Got Wrong (Caught by OPA / Validator / Human Review) |
| :--- | :--- | :--- |
| **Rego Policy Generation (`policygen.py`)** | Used Rego v1 (`import rego.v1`, `deny contains msg if { ... }`) on Round 1; mapped every normalized JSON field path accurately; exempted `wan_interface == null` core routers and `bgp.enabled == false` routers; wrote 19 clear deny rules and 26 unit tests covering positive and negative cases; converged in 3 rounds once given OPA's exact errors. | **Round 1:** Wrote invalid `not some rule in ...` (`illegal negation of 'some'`) and nested `count(deny with input as ...)` (`unexpected with keyword`).<br>**Round 2:** Hallucinated an undefined `merge_objects` function across 10+ unit tests instead of `object.union`. |
| **Audit Explanations & Fix Proposals (`audit.py`)** | Returned valid structured JSON for all 3 devices with `0` dangerous/destructive commands; accurately explained all 20/20 violations in plain English; cited exact management IPs (`10.20.0.1`, `10.12.0.2`, `10.23.0.2`), BGP peer IPs, and lab collector `10.20.0.50`; got VyOS 1.5 `set system syslog remote 10.20.0.50` right on `vyos-r2`; included strong operational notes (simultaneous BGP MD5 cutover, out-of-band console checks). | **VyOS 1.4 vs 1.5 syntax drift:** Proposed legacy `set system syslog host 10.20.0.50 ...` on `vyos-r1`, legacy `set system ntp server 10.20.0.50` on both `vyos-r1` and `vyos-r2`, wrong firewall paths (`set firewall wan_input default-action drop` / `set firewall input default-action drop` instead of `set firewall ipv4 input filter default-action drop`), non-existent `delete service rest-api`/`api`/`http`, and spaced `address-family ipv4 unicast` instead of VyOS 1.5 `address-family ipv4-unicast`.<br>**FRR & host gaps:** Omitted `address-family ipv4 unicast` before `neighbor 10.23.0.2 maximum-prefix 5000`, proposed `sudo systemctl restart sshd` without `sudo sshd -t`, proposed TCP `@@10.20.0.50:514` instead of UDP `@10.20.0.50:514`, and wrote "six policy violations" in `frr-core`'s prose summary when Conftest reported `7`.<br>**Lockout risk:** Proposed `default-action drop` without explicit `action accept` rules for SSH/OSPF/BGP/loopback in the same command batch. |

### 4. CI/CD Gate, Live Deployment, Post-Checks, Remote Syslog & Rollback

Verified end-to-end by `tests/run_e2e.sh` in **4 minutes 37 seconds** (`2026-12-16T10:38:35Z` to `10:43:12Z`, exit `0`; full transcript in [tests/observed_run.log](tests/observed_run.log), structured summary in [tests/e2e_summary.json](tests/e2e_summary.json), and stage-by-stage artifacts under [evidence/](evidence/)):

- **OPA & LLM Health Check**: `opa fmt --diff policy/*.rego` (`0` diffs), `opa check policy/*.rego` (exit `0`), `opa test -v policy/*.rego` (**`PASS: 26/26`**), live LLM ping `0.68s` (`30` tokens -> `READY`). *(Tip: pass `policy/*.rego` rather than bare `policy/` to `opa` commands so JSON reports stored in `policy/` are not loaded as OPA data documents.)*
- **Non-Compliant Push REJECTED (`pre-receive` gate)**: Pushing partially remediated `devices/noncompliant_candidate` (commit `407dc76e`) was blocked with `[CI GATE REJECTED]` and **`57 tests, 52 passed, 0 warnings, 5 failures`** (missing BGP passwords on `frr-core` and `vyos-r2`, unrestricted SSH on `vyos-r1`, permissive WAN input `accept` on `vyos-r1` and `vyos-r2`). Bare repo `refs/heads/main` stayed unchanged at `35c28f0d`.
- **Compliant Push ACCEPTED & Deployed (`pre-receive` + `post-receive`)**: Pushing `devices/compliant` (commit `9759a0e9`) passed `opa check`, `opa test` (`26/26`), and `conftest test` (**`57 tests, 57 passed, 0 failures`** -> `[CI GATE PASSED]`), automatically deployed to `vyos-r1`, `frr-core`, and `vyos-r2` over SSH, converged on attempt 1, and passed all **`8/8`** live post-deploy checks (`ci/post_checks.py`):

| Check | Node | Target | Status | Observed Detail |
| :---: | :--- | :--- | :---: | :--- |
| OSPF | `vyos-r1` | `10.255.0.2` (`10.12.0.2`) | **PASS** | `state=Full/Backup` |
| OSPF | `frr-core` | `10.255.0.1` (`10.12.0.1`) | **PASS** | `state=Full/DR` |
| BGP | `frr-core` | `10.23.0.2` (AS `65002`) | **PASS** | `state=Established, pfxRcd=2` |
| BGP | `vyos-r2` | `10.23.0.1` (AS `65001`) | **PASS** | `state=Established, pfxRcd=5` |
| PING | `client1` | `10.20.0.1` (`vyos-r1` LAN) | **PASS** | `0% packet loss`, avg `9.63 ms` |
| PING | `client1` | `10.255.0.2` (`frr-core` lo) | **PASS** | `0% packet loss`, avg `12.32 ms` |
| PING | `client1` | `10.255.0.3` (`vyos-r2` lo) | **PASS** | `0% packet loss`, avg `16.18 ms` |
| PING | `client1` | `198.51.100.1` (`vyos-r2` far LAN) | **PASS** | `0% packet loss`, avg `16.24 ms` |

- **Post-Deploy Live Compliance & Remote Syslog**: Fresh SSH export from the live routers passed Conftest **`57 tests, 57 passed, 0 warnings, 0 failures`** (`[CI DEPLOY PASSED]`), and `/var/log/network-devices.log` on `ci` recorded **`1,486` lines** including live remote syslog messages from all three routers (`vyos-r1`, `frr-core`, `vyos-r2`).
- **Rollback & Parity Verification**: `python3 devices/rollback.py --target baseline` restored all three routers cleanly with **`8/8`** routing and `client1` ping checks intact (`0% packet loss`), and a fresh live export + Conftest confirmed all **`20` baseline failures** returned with byte-for-byte JSON parity against the initial baseline export. `tests/test_pipeline.py` passed **`4/4`** assertions (`15` files scanned, `4` secret patterns checked, `0` leaks, `.env` mode `0o600`).

---

## Known Limits

- **Lab-only scope & credentials**: All routing topologies, RFC 1918 / RFC 5737 addresses, and placeholder passwords (`ChangeMe-Lab-Passw0rd`, `ChangeMe-Lab-BgpKey`, `ChangeMe-Lab-ApiKey`) are strictly for this isolated GNS3 lab.
- **No automatic LLM-to-router execution**: `policy/audit.py` is intentionally audit-only. As the table above shows, even a strong 35B model mixes VyOS 1.4 and VyOS 1.5 CLI syntax and omits firewall lockout guardrails; human review plus the Git `pre-receive` gate are mandatory.
- **NTP server reachability in lab**: `10.20.0.50` (`ci`) is configured as the NTP target in the baseline compliance schema to validate router configuration syntax and policy enforcement; running a full stratum NTP daemon on `ci` is out of scope for the compliance gate demo, whereas `rsyslog` UDP/514 is live and actively receives router logs in `/var/log/network-devices.log`.
- **LLM inference latency**: Policy generation took ~94–105 seconds per round (~5 minutes for 3 rounds) and per-device audit analysis took ~33–47 seconds per router in the final end-to-end run on the configured local runtime.
