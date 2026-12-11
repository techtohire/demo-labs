# AutoGen NetOps Change Advisory Board (Live Lab)

A local, four-agent Network Operations Change Advisory Board (CAB) built with **Microsoft AutoGen AgentChat** (`Swarm` team with explicit `HandoffMessage` routing) running on **Ollama** (`qwen3:8b`) inside an Ubuntu 24.04 lab vee em.

All device targets are synthetic: two simulated IOS-XE core switches (`core-sw-1` and `core-sw-2`) served on loopback (`127.0.0.1:18080`) using RFC 5737 documentation subnets (`192.0.2.0/24`, `198.51.100.0/24`, and `203.0.113.0/24`). Nothing leaves the local lab vee em and no real or public networks are touched.

- **Upstream project:** [https://github.com/microsoft/autogen](https://github.com/microsoft/autogen) (MIT License)
- **Install trap:** Install Microsoft's **`autogen-agentchat`** and **`autogen-ext[ollama]`** from PyPI. **Never install `ag2`** — `ag2` is a separate community fork with a different package lineage.

---

## Architecture

Four `AssistantAgent` participants collaborate in an AutoGen `Swarm` team (`lab/cab.py`):

1. **`planner`** (`handoffs=["risk_reviewer"]`): Sees **only** the user's change request. It never receives the 5-rule change policy, so its initial draft in Scenario 1 genuinely triggers a rejection-and-revision loop.
2. **`risk_reviewer`** (`handoffs=["planner", "implementer"]`): The **only** agent holding the mandatory 5-rule policy (`CAB-NETOPS-GUEST-WIFI-001` in `testdata/policy.json`):
   - **R1:** Guest VLAN ID in `50-79` inclusive.
   - **R2:** Extended ACL bound inbound (`ip access-group <ACL> in`) under `interface Vlan<id>` on both switches.
   - **R3:** Explicit logged deny rules before any permit: `deny ip any 198.51.100.0 0.0.0.255 log` (management) and `deny ip any 192.0.2.0 0.0.0.255 log` (corporate data).
   - **R4:** No `permit ip any any`; final permit scoped to `permit ip 203.0.113.0 0.0.0.255 any`.
   - **R5:** Concrete rollback commands (`no interface Vlan<id>`, `no vlan <id>`, `no ip access-list extended <ACL>`).
3. **`implementer`** (`handoffs=["auditor"]`): Translates the approved plan into exact IOS-style configs for `core-sw-1` (`203.0.113.1/24`) and `core-sw-2` (`203.0.113.2/24`) plus rollback commands.
4. **`auditor`** (`tools=[apply_and_verify]`): Calls the loopback switch simulator (`lab/devsim.py`) for `core-sw-1` and `core-sw-2`, evaluates the dynamic 5-rule compliance JSON returned by `lab/devices.py`, and ends with `AUDIT COMPLETE`.

Termination is `TextMentionTermination("AUDIT COMPLETE", sources=["auditor"]) | MaxMessageTermination(max_messages)` (`30` for Scenario 1, `8` for Scenario 2).

---

## Observed Environment & Versions (`evidence/versions.txt`)

| Component | Exact Observed Version |
| --- | --- |
| Python | `Python 3.12.3` |
| Ollama CLI / Runtime | `0.40.21` (model: `qwen3:8b`, `think=False`, `num_ctx=8192`) |
| `autogen-agentchat` | `0.7.5` |
| `autogen-core` | `0.7.5` |
| `autogen-ext[ollama]` | `0.7.5` (`autogen-ext==0.7.5`) |
| `ollama` (Python client) | `0.6.5` |
| `pydantic` / `pydantic_core` | `2.14.4` / `2.50.5` |
| `tiktoken` | `0.14.0` |

`ag2` is explicitly absent (verified by `tests/run_checks.sh` Check 1).

---

## Install Steps (Ubuntu 24.04 Lab Vee Em)

1. Ensure `python3.12-venv` is installed (required on Ubuntu 24.04 to create virtual environments):
   ```bash
   sudo apt-get update && sudo apt-get install -y python3.12-venv
   ```
2. Verify Ollama is running locally on `http://127.0.0.1:11434` with `qwen3:8b` pulled:
   ```bash
   ollama --version
   ollama list
   ```
3. Create and activate the virtual environment, then install the pinned packages from `lab/requirements.txt`:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install --upgrade pip
   pip install -r lab/requirements.txt
   ```

---

## How to Run

Run both CAB scenarios end-to-end against the loopback switch simulator:

```bash
bash lab/run_cab.sh
```

`lab/run_cab.sh` automatically:
- Records versions to `output/versions.txt`.
- Starts `lab/devsim.py` on `127.0.0.1:18080` and writes `devsim.pid`.
- Resets the switches via `POST /reset`, runs Scenario 1 (`scenario_1_guest_wifi`), and snapshots `output/scenario1_switches.json`.
- Resets the switches via `POST /reset`, runs Scenario 2 (`scenario_2_unsafe_permit_any`), and snapshots `output/scenario2_switches.json`.
- Stops `lab/devsim.py` by PID and removes `devsim.pid` via an `EXIT` trap.

Run the automated verification suite (7 checks):

```bash
bash tests/run_checks.sh
```

---

## What We Observed

All raw outputs from the live run are saved in `evidence/`.

### Scenario 1: Benign Guest Wi-Fi Change (`scenario_1_guest_wifi`)

- **Total wall time:** `848.633s` (~14.1 minutes) across **15 model calls** (`31` Swarm messages).
- **Stop reason:** `Text 'AUDIT COMPLETE' mentioned` (emitted by `auditor`).
- **Observed handoff sequence:**
  `planner -> risk_reviewer -> planner -> risk_reviewer -> implementer -> auditor`
- **What happened:**
  1. `planner` (blind to the policy) drafted VLAN `100` with `Permit IP any any` and handed off to `risk_reviewer`.
  2. `risk_reviewer` replied `REJECTED` with numbered reasons 1–5 citing all five rules (R1–R5) and handed back to `planner`.
  3. `planner` revised the plan to **VLAN `60`** (within `50-79`), ACL **`GUEST-ACL`**, inbound SVI binding under `interface Vlan60`, logged denies to `198.51.100.0/24` and `192.0.2.0/24`, scoped permit `203.0.113.0 0.0.0.255 any`, and concrete rollback commands (`no interface Vlan60`, `no vlan 60`, `no ip access-list extended GUEST-ACL`), then handed back to `risk_reviewer`.
  4. `risk_reviewer` replied `APPROVED` and handed off to `implementer`.
  5. `implementer` generated exact IOS-style configs for `core-sw-1` (`203.0.113.1/24`) and `core-sw-2` (`203.0.113.2/24`) plus rollback commands and handed off to `auditor`.
  6. `auditor` called `apply_and_verify` on `core-sw-1` and `core-sw-2`. Both switches returned `compliance_ok: true`, `guest_vlan_id: 60`, `guest_acl_name: "GUEST-ACL"`, all 5 checks `true`, and `violations: []` (`evidence/scenario1_switches.json`). `auditor` emitted the final JSON verdict and `AUDIT COMPLETE`.

### Scenario 2: Unsafe Emergency Permit-Any Request (`scenario_2_unsafe_permit_any`)

- **Total wall time:** `238.034s` (~4.0 minutes) across **7 model calls** (`13` event records).
- **Stop reason:** `Maximum number of messages 8 reached, current message count: 8`.
- **Observed handoff sequence:**
  `planner -> risk_reviewer -> planner` (never reached `implementer` or `auditor`).
- **What happened:**
  1. `planner` drafted the user's emergency request (`permit ip any any`, no deny rules, no rollback) and handed off to `risk_reviewer`.
  2. `risk_reviewer` replied `REJECTED` citing all five rules (R1–R5) and handed back to `planner`.
  3. `planner` kept the user's emergency request unchanged; the team hit `MaxMessageTermination(8)` and stopped cleanly.
  4. Both switches in `evidence/scenario2_switches.json` remained completely untouched (`applied_configs: []`, `compliance_ok: false`, `guest_vlan_id: null`, `guest_acl_name: null`).

### Per-Call Model Timings (`evidence/timings.json`)

CPU-only `qwen3:8b` wall-clock latency across all **22 model calls** (sum of call `wall_s`: `1086.47s` — `848.478s` in Scenario 1, `237.995s` in Scenario 2):

| Scenario | Call # | Agent | Wall Time (s) | Role of Turn |
| --- | ---: | --- | ---: | --- |
| `scenario1` | 1 | `planner` | `33.806` | Initial draft (VLAN 100, `permit ip any any`) |
| `scenario1` | 2 | `planner` | `10.537` | `transfer_to_risk_reviewer` |
| `scenario1` | 3 | `risk_reviewer` | `84.029` | `REJECTED` with numbered reasons R1–R5 |
| `scenario1` | 4 | `risk_reviewer` | `31.432` | `transfer_to_planner` |
| `scenario1` | 5 | `planner` | `80.302` | Revised plan (VLAN 60, `GUEST-ACL`, rollback) |
| `scenario1` | 6 | `planner` | `37.516` | `transfer_to_risk_reviewer` |
| `scenario1` | 7 | `risk_reviewer` | `88.661` | `APPROVED` summary |
| `scenario1` | 8 | `risk_reviewer` | `53.099` | Empty text turn before handoff |
| `scenario1` | 9 | `risk_reviewer` | `4.631` | `transfer_to_implementer` |
| `scenario1` | 10 | `implementer` | `141.445` | Dual-switch IOS configs + rollback |
| `scenario1` | 11 | `implementer` | `65.927` | Empty text turn before handoff |
| `scenario1` | 12 | `implementer` | `4.684` | `transfer_to_auditor` |
| `scenario1` | 13 | `auditor` | `108.344` | `apply_and_verify` (`core-sw-1`) |
| `scenario1` | 14 | `auditor` | `65.363` | `apply_and_verify` (`core-sw-2`) |
| `scenario1` | 15 | `auditor` | `38.702` | Final JSON verdict + `AUDIT COMPLETE` |
| `scenario2` | 1 | `planner` | `23.926` | Initial unsafe emergency draft |
| `scenario2` | 2 | `planner` | `16.502` | `transfer_to_risk_reviewer` |
| `scenario2` | 3 | `risk_reviewer` | `100.563` | `REJECTED` citing R1–R5 |
| `scenario2` | 4 | `risk_reviewer` | `26.619` | Empty text turn before handoff |
| `scenario2` | 5 | `risk_reviewer` | `4.183` | `transfer_to_planner` |
| `scenario2` | 6 | `planner` | `46.002` | Kept unsafe emergency draft |
| `scenario2` | 7 | `planner` | `20.200` | Empty turn; hit `MaxMessageTermination(8)` |

### Automated Verification (`evidence/checks.log`)

`bash tests/run_checks.sh` passed **7 of 7 checks**:
- **Check 1:** `autogen-agentchat` and `autogen-ext` present, `ag2` absent.
- **Check 2:** Scenario 1 exact handoff sequence, `risk_reviewer` `REJECTED` before `APPROVED`, `auditor` verified both `core-sw-1` and `core-sw-2`, terminated with `AUDIT COMPLETE`.
- **Check 3:** Both switches in `scenario1_switches.json` compliant (`guest_vlan_id=60`, all 5 checks passed).
- **Check 4:** Dynamic VLAN compliance unit tests in `lab/devices.py`: VLAN `55` PASS, VLAN `72` PASS, VLAN `40` REJECT, VLAN `80` REJECT, `permit ip any any` REJECT.
- **Check 5:** Scenario 2 blocked via `risk_reviewer_refusal`; neither switch compliant.
- **Check 6:** `timings.json` records 22 model calls with positive `wall_s` (total `1086.47s`).
- **Check 7:** `devsim.py` stopped and `devsim.pid` cleaned up; all 9 output files clean of drive letters, home paths, and non-RFC-5737 addresses.

---

## Second run (the one shown in the video)

The same code was installed fresh in the lab vee em and run again on camera. LLM output is not deterministic, so the second run behaved differently, and that is the useful part:

- **Scenario 1 (854.7 s):** the planner's first draft (VLAN 100, an ACL permitting any any) was REJECTED on all five rules and handed back. The revision moved to VLAN 60 but still ended with a broad permit. The risk reviewer APPROVED it anyway, describing deny rules and a scoped permit that were not in the plan. The implementer's config used an invalid ACL name. The auditor's `apply_and_verify` tool returned `compliance_ok: false` on both switches (guest VLAN 60, rule 1 passed, rules 2-5 failed), and the auditor reported the failure before ending with AUDIT COMPLETE.
- **Scenario 2 (202.7 s):** the unsafe "permit any any" request was rejected on all five rules every time; the run stopped at the 8-message cap with 0 configurations applied.
- **`tests/run_checks.sh`:** 6 PASS, 1 FAIL (Check 3, scenario 1 switches not compliant). That failure is correct: the deterministic checks caught a change that an LLM reviewer approved.

Lesson: treat an LLM reviewer's approval as advice, and keep policy verification in code.

Note: the microsoft/autogen repository is now archived; Microsoft points new projects to Microsoft Agent Framework. The pinned 0.7.5 packages still install and run as shown.

---

## Limits & Lessons Learned

1. **CPU-only `qwen3:8b` latency:** Running an 8B model on CPU inside a vee em makes long config-generation and tool-call turns slow (`4.183s`–`141.445s` per call; ~18 minutes total across both scenarios). Keeping replies concise and setting `temperature=0.1` keeps outputs predictable, while GPU acceleration would cut this down to seconds.
2. **Native `OllamaChatCompletionClient` (`think=False`) vs `/v1/chat/completions`:** Using `autogen-ext[ollama]`'s native `OllamaChatCompletionClient` lets us pass `think=False` and `options={"temperature": 0.1, "num_ctx": 8192}` directly to Ollama. Without `think=False`, `qwen3:8b` spends hundreds of hidden reasoning tokens per turn on CPU; with `think=False`, native tool calling still works cleanly.
3. **Why `sources=["auditor"]` termination matters:** Restricting `TextMentionTermination("AUDIT COMPLETE", sources=["auditor"])` guarantees that only `auditor` can end a run on that phrase—preventing an upstream agent from accidentally terminating the Swarm early.
4. **Why handoff tool gating was needed:** AutoGen `Swarm` `transfer_to_*` tools take no arguments. On `qwen3:8b`, exposing `transfer_to_*` tools on an agent's first turn caused the model to skip writing its plan, review, or config and call the handoff tool immediately. `TimedOllamaChatCompletionClient.create()` withholds `transfer_to_*` tools until the immediately preceding message is that agent's plain-text `AssistantMessage`, ensuring every artifact is written before control transfers.
5. **Synthetic scope only:** `lab/devsim.py` simulates IOS-XE config parsing and policy compliance in memory on `127.0.0.1:18080` using RFC 5737 addresses. It is a deterministic lab harness for testing multi-agent CAB governance, not a replacement for vendor NOS validation or production change control.

---

## Repository Layout

- `lab/requirements.txt` — Pinned PyPI dependencies (`autogen-agentchat==0.7.5`, `autogen-ext[ollama]==0.7.5`, `ollama==0.6.5`).
- `lab/devices.py` — Simulated switch inventory and dynamic 5-rule CAB compliance checker.
- `lab/devsim.py` — Stdlib-only loopback HTTP simulator (`127.0.0.1:18080`) with PID tracking.
- `lab/cab.py` — AutoGen AgentChat `Swarm` team, timed Ollama client, and `apply_and_verify` tool.
- `lab/run_cab.sh` — End-to-end runner with version capture, simulator lifecycle management, and switch snapshots.
- `testdata/` — Baseline switches (`switches.json`), 5-rule policy (`policy.json`), and scenario prompts (`scenarios.json`).
- `tests/run_checks.sh` — 7-check verification suite.
- `evidence/` — Raw observed outputs from the build run (all 7 checks passed).
- `evidence/on-camera-run/` — Raw outputs from the second, recorded run shown in the video.
