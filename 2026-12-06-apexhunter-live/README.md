# ApexHunter Live-Lab Demo: Beacon to Breach

An offline-first, autonomous SOC threat-hunting demo lab built around [ApexHunter](https://github.com/bogdanticu88/ApexHunter), running live inside an isolated Ubuntu 24.04 lab vee em (`demo@demo-lab`) with DuckDB, YAML hunting playbooks, local threat-intelligence enrichment, and local Ollama (`qwen3:8b`).

> **Scope & Safety Notice:** All telemetry, indicators, hosts, and user accounts in this lab are 100% synthetic. Every hunt runs offline inside an isolated Ubuntu 24.04 lab vee em using RFC 5737 documentation IP ranges (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`) and reserved `.example` / `.test` domains. No third-party or public systems are targeted.

## Upstream Project

- **Tool:** ApexHunter — Autonomous, Agentic Threat Hunting Playbook Executor (Offline-first, DuckDB + YAML + Ollama)
- **Upstream Repository:** <https://github.com/bogdanticu88/ApexHunter>
- **License:** MIT
- **Branch:** `master`
- **Verified Commit:** `340325973895c3ce04c3f9ffda29c48fc5021693` (`Update README: Add PyPI installation method`)

No upstream source code is cloned or vendored into this lab repository. This folder contains only our own synthetic telemetry generator, threat-intelligence feed, hunting playbooks, minimal upstream bugfix patches, runner/verification scripts, captured evidence, and documentation.

## Repository Layout

- `lab/generate_logs.py` — Deterministic Python 3 stdlib generator (`--seed 20260415`) producing matching `clean/` and `incident/` CSV telemetry (`zeek_conn.csv`, `zeek_dns.csv`, `sysmon_logs.csv`, `security_logs.csv`).
- `lab/intel/c2_indicators.csv` — Local threat-intelligence feed (active synthetic C2 IOCs + unused decoy IOCs).
- `lab/playbooks/beacon_to_breach.yaml` — Five-stage SOC threat hunt (4 chained deterministic DuckDB SQL steps + TI enrichment + Step 5 agentic LLM SQL generation and triage).
- `lab/playbooks/clean_baseline.yaml` — False-positive validation hunt running the 4 deterministic SQL rules across the clean baseline dataset.
- `lab/patches/` — Two minimal bugfix patches for upstream commit `340325973895c3ce04c3f9ffda29c48fc5021693`.
- `lab/install_notes.md` — Detailed installation and runtime notes for the Ubuntu 24.04 lab vee em.
- `lab/run_hunt.sh` — End-to-end runner script for both playbooks inside the lab vee em.
- `tests/run_checks.sh` — Automated verification suite (dataset hygiene, incident/clean JSON & Markdown assertions, `git apply --check` on both patches).
- `evidence/` — Captured JSON reports, Markdown reports (with MITRE ATT&CK Navigator JSON and Mermaid diagrams), CLI logs, `run_checks.log`, and `pytest.log`.

## Installation (Ubuntu 24.04 Lab Vee Em)

These are the exact steps verified inside the Ubuntu 24.04 lab vee em (`demo@demo-lab`, Python 3.12.3, local Ollama at `http://127.0.0.1:11434` with `qwen3:8b`):

1. **Confirm local Ollama and `qwen3:8b` are available:**
   ```bash
   curl -s http://127.0.0.1:11434/api/tags
   ```

2. **Install `python3.12-venv` (required on a fresh Ubuntu 24.04 image):**
   ```bash
   sudo apt-get update
   sudo apt-get install -y python3.12-venv
   ```

3. **Clone upstream ApexHunter at the verified commit and create a virtual environment:**
   ```bash
   mkdir -p ~/swarm-apexhunter
   cd ~/swarm-apexhunter
   git clone --branch master https://github.com/bogdanticu88/ApexHunter.git
   cd ApexHunter
   git checkout 340325973895c3ce04c3f9ffda29c48fc5021693

   python3 -m venv ~/swarm-apexhunter/venv
   source ~/swarm-apexhunter/venv/bin/activate
   pip install --upgrade pip
   ```

4. **Install dependencies and ApexHunter in editable mode:**
   ```bash
   pip install -r requirements.txt
   pip install -e .
   ```
   *(Installing `requirements.txt` first is necessary because upstream `pyproject.toml` omits `python-evtx`, `sqlparse`, and `pytest`.)*

5. **Apply the two minimal upstream bugfix patches from `lab/patches/`:**
   - `lab/patches/01-fix-loader-return-conn.patch` (`apexhunter/loader.py`): Moves `SET enable_external_access=false;` and `return self.conn` out of `_load_evtx()` to the end of `DataLoader.load_all()` so `load_all()` returns the DuckDB connection instead of `None`.
   - `lab/patches/02-fix-reporter-json-timestamp.patch` (`apexhunter/reporter.py`): Adds an ISO-8601 `default` serializer to `json.dump(...)` in `Reporter.export_json()` so DuckDB `TIMESTAMP` (`pandas.Timestamp`) values do not fail JSON export with `TypeError`.

   ```bash
   cd ~/swarm-apexhunter/ApexHunter
   git apply --check ~/swarm-apexhunter/patches/01-fix-loader-return-conn.patch
   git apply --check ~/swarm-apexhunter/patches/02-fix-reporter-json-timestamp.patch
   git apply ~/swarm-apexhunter/patches/01-fix-loader-return-conn.patch
   git apply ~/swarm-apexhunter/patches/02-fix-reporter-json-timestamp.patch
   ```

6. **Verify upstream unit tests:**
   ```bash
   pytest -v
   ```
   Observed result (`evidence/pytest.log`): **4 passed in 0.62s**.

## How to Run

Copy `lab/generate_logs.py`, `lab/intel/`, `lab/playbooks/`, `lab/patches/`, `lab/run_hunt.sh`, and `tests/run_checks.sh` into `~/swarm-apexhunter/` inside the lab vee em, then run:

```bash
chmod +x ~/swarm-apexhunter/run_hunt.sh ~/swarm-apexhunter/tests/run_checks.sh
~/swarm-apexhunter/run_hunt.sh
~/swarm-apexhunter/tests/run_checks.sh
```

`run_hunt.sh` performs four stages:
1. Confirms `qwen3:8b` is served by local Ollama at `http://127.0.0.1:11434`.
2. Generates deterministic synthetic datasets (`--seed 20260415`) into `~/swarm-apexhunter/data/{clean,incident}/`.
3. Runs `apexhunter run` with `beacon_to_breach.yaml` against `data/incident/`.
4. Runs `apexhunter run` with `clean_baseline.yaml` against `data/clean/`.

## Observed Results

### Synthetic Dataset Summary

Both `clean/` and `incident/` share identical DuckDB table schemas across 4 CSV files:

| Table (`CSV`) | `clean/` rows | `incident/` rows |
| --- | ---: | ---: |
| `zeek_conn` (`zeek_conn.csv`) | 460 | 526 |
| `zeek_dns` (`zeek_dns.csv`) | 218 | 224 |
| `sysmon_logs` (`sysmon_logs.csv`) | 270 | 280 |
| `security_logs` (`security_logs.csv`) | 187 | 196 |

### 1. `beacon_to_breach.yaml` (`data/incident/`)

- **Wall-clock runtime:** **595s** (3 CPU-only `qwen3:8b` calls: Step 1 TI triage, Step 5 agentic SQL generation, Step 5 triage).
- **Evidence:** `evidence/beacon_to_breach.json`, `evidence/beacon_to_breach.md`, `evidence/beacon_to_breach.log`.

| Step ID | Query Type | Hits | LLM Suspicious | Confidence | Key Observed Findings |
| --- | --- | ---: | :---: | :---: | --- |
| `step1_c2_beaconing` | `sql` + TI + LLM | **1** | `True` | **95%** | `WS-FIN-04.corp.example` (`192.0.2.44`) -> `203.0.113.77:443` (`cdn-telemetry.updates.test`), 59 beacon intervals, `59.98s` avg (`1.94s` stddev). TI `_enrichment` matched `OP-BEACON-DEMO` (high confidence). |
| `step2_initial_access_office_ps` | `sql` (chained) | **1** | N/A | N/A | `EXCEL.EXE` -> `powershell.exe -NoP -W Hidden -EncodedCommand ...` on `WS-FIN-04.corp.example` as `CORP\j.carter`. |
| `step3_credential_dump` | `sql` (chained) | **2** | N/A | N/A | Sysmon Event 1 (`rundll32.exe %SystemRoot%\System32\comsvcs.dll, MiniDump 612 %SystemRoot%\Temp\lsass_dmp.bin full`) + Event 10 (`rundll32.exe` -> `%SystemRoot%\System32\lsass.exe`, `granted_access=4112`). |
| `step4_lateral_movement_pth` | `sql` (chained) | **4** | N/A | N/A | Security Event 4624 Type 3 NTLM `KeyLength=0` as `svc_backup` from `192.0.2.44` to `DC-01.corp.example` (`198.51.100.10`) x2 and `FS-02.corp.example` (`198.51.100.20`) x2. |
| `step5_agentic_post_compromise` | `agentic` + LLM | **2** | `True` | **85%** | On `FS-02.corp.example` (`198.51.100.20`) as `CORP\svc_backup`: Event 1 `schtasks.exe /Create /TN \CorpSync\NightlyAuditSync ... /RU SYSTEM` + Event 11 `%ProgramData%\CorpSync\fin_q1_archive.zip`. |

**Exact DuckDB SQL written by `qwen3:8b` in Step 5 (`query_type: agentic`):**

```sql
SELECT * FROM sysmon_logs WHERE process_name = 'schtasks.exe' OR target_filename LIKE '%.zip'
```

**Report Outputs (`evidence/beacon_to_breach.md`):**
- Embedded **MITRE ATT&CK Navigator v4.4 JSON** layer covering 7 techniques: `T1071.001`, `T1566.001`, `T1059.001`, `T1003.001`, `T1550.002`, `T1053.005`, `T1041`.
- Embedded **Mermaid `graph TD`** execution flow tracing all 5 steps and flagging `step1_c2_beaconing` and `step5_agentic_post_compromise` as `SUSPICIOUS`.

### 2. `clean_baseline.yaml` (`data/clean/`)

- **Wall-clock runtime:** **2s** (deterministic DuckDB SQL only, 0 LLM calls).
- **Evidence:** `evidence/clean_baseline.json`, `evidence/clean_baseline.md`, `evidence/clean_baseline.log`.
- **Observed hit counts:** **0** hits across all 4 deterministic detection steps (`step1_c2_beaconing`: 0, `step2_initial_access_office_ps`: 0, `step3_credential_dump`: 0, `step4_lateral_movement_pth`: 0), confirming zero false positives against normal corporate browsing, SMB/Kerberos traffic, and legitimate `svc_backup` activity from `BACKUP-01.corp.example` (`198.51.100.50`).

### 3. Automated Verification (`tests/run_checks.sh`)

All 4 checks passed (`evidence/run_checks.log`):
- `[CHECK 1]` Verified all 8 CSV files use only RFC 5737 IPs, `.test`/`.example` domains, and zero Windows drive letters.
- `[CHECK 2]` Verified incident JSON & Markdown reports (`step1=1, step2=1, step3=2, step4=4, step5_agentic=2`, TI `_enrichment`, LLM analysis, ATT&CK Navigator JSON, and Mermaid diagram).
- `[CHECK 3]` Verified clean-baseline JSON & Markdown reports (0 hits across all 4 deterministic steps).
- `[CHECK 4]` Verified both patches in `lab/patches/` pass `git apply --check` on a clean checkout.

## Limits & Caveats

- **CPU-only Ollama latency:** Running `qwen3:8b` on CPU inside the lab vee em with Ollama's default thinking mode enabled took **595s** for 3 LLM calls (roughly 2–3+ minutes per call). By contrast, the 4-step deterministic SQL baseline completed in **2s**. In production or GPU-backed environments, inference latency is substantially lower.
- **Upstream bugs patched in this lab:** At commit `340325973895c3ce04c3f9ffda29c48fc5021693`, ApexHunter required two minimal patches (`01-fix-loader-return-conn.patch` and `02-fix-reporter-json-timestamp.patch`) to execute playbooks and export timestamped JSON reports cleanly. Additionally, `pyproject.toml` omits `python-evtx`, `sqlparse`, and `pytest`, requiring `pip install -r requirements.txt` first; `output_vars` template substitution applies only to `query` fields (not `description` or `llm_instruction`); and `--markdown` invokes `xdg-open`, which prints a harmless `Gtk-WARNING` in headless SSH sessions.
- **Synthetic offline telemetry:** The dataset is a deterministic, self-contained CSV simulation of a single "Beacon to Breach" attack chain rather than a live multi-host SIEM stream. In Step 5, the agentic query was scoped to `sysmon_logs` for scheduled-task persistence and archive staging, so the separate 48 MB outbound HTTPS exfiltration row in `zeek_conn` was not queried in that single-table step.

## Live Run Shown in the Video (2026-12-06)

The video walks through a second, fully on-camera run in a fresh copy of the same lab vee em, using the files in this folder:

- Fresh `python3 -m venv`, clone pinned at `3403259`, `pip install -r requirements.txt` and `pip install -e .`; the 4 upstream unit tests pass.
- Unpatched run: `'NoneType' object has no attribute 'execute'` and 0 hits. Both patches apply cleanly with `git apply --check` and fix it.
- `beacon_to_breach.yaml` (run through `lab/hunt_verbose.py`, which only raises the CLI log level to INFO so each step is visible):
  - Step 1: 1 hit, WS-FIN-04 beaconing to 203.0.113.77:443 (59 beacons, average 59.98 s, stddev 1.94 s), matched to TI campaign OP-BEACON-DEMO (high). LLM triage confidence 95%.
  - Step 2: 1 hit, EXCEL.EXE spawning hidden encoded PowerShell as CORP\j.carter.
  - Step 3: 2 hits, comsvcs.dll MiniDump plus Sysmon Event 10 access to lsass.exe.
  - Step 4: 4 hits, NTLM Type 3 logons with KeyLength 0 as svc_backup to DC-01 and FS-02 (pass-the-hash pattern).
  - Step 5 (agentic): `qwen3:8b` wrote `SELECT * FROM sysmon_logs WHERE ts > (SELECT MIN(ts) FROM step4_lateral_movement_pth) AND (process_name = 'schtasks.exe' OR target_filename LIKE '%.zip')`, which found 2 hits (scheduled task NightlyAuditSync as SYSTEM and fin_q1_archive.zip staged in ProgramData). LLM confidence 90%.
  - CPU-only model time: about 2m41s for step 1 triage, 17m08s for agentic query generation, 2m21s for final triage (about 22.5 minutes total).
- `clean_baseline.yaml`: 0 hits on all 4 steps in 17.7 s.
- `tests/run_checks.sh`: ALL CHECKS PASSED.

Evidence files in `evidence/` are from the agent's verification run; home-directory paths in logs are shortened to `~`.
