# Observed Evidence Bundle Index

All artifacts in this directory were captured live on `2026-12-16` (`13:00:09Z` – `13:14:00Z`) inside the Ubuntu 24.04 Hyper-V guest `demo-lab` running GNS3 `2.2.63` with real VyOS (`2026.12.15-0019-rolling`), Ubuntu/FRR (`8.4.4-1.1ubuntu6.8`), Open vSwitch (`gns3/openvswitch`), `ci`, and `client1` nodes.

Every artifact has been verified free of `.env` URLs, API keys, Windows paths, real hostnames, and external credentials. Only RFC 1918 / RFC 5737 lab addresses and lab placeholder credentials are present.

## Summary of Observed Live Runs

| Stage | Directory | Outcome | Key Observed Metrics |
| :--- | :--- | :--- | :--- |
| **1. Tooling-as-Judge & LLM Evaluation** | `01_llm_eval/` | **PASS** | 5/5 synthetic broken suites rejected (`linter.py` + `robot --dryrun`); unguided `qwen4-35b-a3b` probe caught **59 defects** (`66.44s`, `finish_reason=length`, `2400` completion tokens); libdoc-guided `suitegen.py` produced 3 clean suites (23 tests, `0` defects) on Round 1 (`27.79s` reject `rc=2` / `27.68s` approve `rc=0`) |
| **2. Baseline Robot Assurance** | `02_baseline/` | **PASS** | **`23/23 PASS`** (`01_routing` 14/14, `02_reachability` 6/6, `03_management` 3/3) |
| **3. CI Push #1 (`GOOD`)** | `03_good_push/` | **PASS** | `c57a225a -> c7fc379b`, `status=PASS`, pre `23/23`, post `23/23`, `frr-core PfxRcd=3` (`Description: eBGP peer to vyos-r2 AS65002`), `vyos-r1` learned `10.255.0.33/32` via OSPF (`* 10.12.0.2, via eth1`) |
| **4. CI Push #2 (`BROKEN`)** | `04_broken_push/` | **ROLLED_BACK** | `c7fc379b -> 5a3288a2`, pre `23/23`, post **`10 passed, 13 failed`** (`rc=13`), `qwen4-35b-a3b` read-only explanation in `42.23s` (`6508` tokens), auto-rollback to `c7fc379b`, recovery **`23/23 PASS`** |
| **5. CI Push #3 (`FIXED`)** | `05_fixed_push/` | **PASS** | `5a3288a2 -> 8176b19a` (fast-forward, no force-push), pre `23/23`, post **`23/23 PASS`**, `last_good_rev` updated to `8176b19a` |
| **6. Manual Baseline Rollback & Reset** | `06_rollback_baseline/` | **PASS** | `rollback.py --target baseline` -> **`23/23 PASS`**, `frr-core PfxRcd=2`, `10.255.0.33/32` removed (`% Network not in table`), CI repo cleanly re-seeded (`35aff6d0`), GNS3 `8/8` nodes started, `6.1Gi / 15Gi` RAM used (`9.5Gi` available) |

## Artifact Manifest

### `01_llm_eval/` — Linter Negative Checks & Unguided vs. Libdoc-Guided LLM Evaluation
- `01_suitegen_and_linter.log` — Live stdout from `tests/test_linter_and_llm.py` covering Test 1A (5 negative + 3 committed positive checks), Test 1B (unguided `qwen4-35b-a3b`), and Test 1C (`suitegen.py` reject `n` and approve `y`).
- `llm_eval.json` — Machine-readable evaluation report (`overall_passed: true`), token counts, latencies, and all 59 unguided defect lines.
- `suitegen_log.json` — Production `assurance/suitegen.py` log recording Round 1 generation (`36.78s`, `1916` prompt / `1090` completion tokens, `0` errors, `approved_by_human: true`).
- `unguided_suite.robot` — Verbatim unguided output from `qwen4-35b-a3b` without libdoc constraints (truncated at 2,400 completion tokens with disallowed `SSHLibrary`, custom `*** Keywords ***`, deprecated `[Return]`, and invented keywords).

### `02_baseline/` — Baseline Live Robot Framework Assurance Run
- `robot_stdout.txt` — Console output showing `23 tests, 23 passed, 0 failed`.
- `output.xml` — Full Robot Framework 7.5.1 execution XML against live `vyos-r1`, `frr-core`, `vyos-r2`, and `client1`.
- `report.html` — Light-theme Robot Framework HTML summary report (`23/23 PASS`).
- `log.html` — Detailed per-keyword Scrapli command and verification log.

### `03_good_push/` — CI Pipeline Push #1 (`GOOD`: BGP Description + `10.255.0.33/32`)
- `git_push.log` — Complete `git commit` + `git push origin main` output showing pre-snapshot (`23/23`), live deploy, and post-change assurance (`23/23`).
- `change.diff` — Unified diff of `devices/frr-core/frr.conf`, `devices/vyos-r1.set`, and `devices/vyos-r2.set`.
- `result.json` — Pipeline run summary (`status: "PASS"`, `c57a225a -> c7fc379b`).
- `post_report.html` — Post-change Robot Framework HTML report (`23/23 PASS`).
- `live_routes.txt` — Live `vtysh` BGP summary (`PfxRcd=3`), neighbor description (`eBGP peer to vyos-r2 AS65002`), and `vyos-r1` OSPF route for `10.255.0.33/32`.

### `04_broken_push/` — CI Pipeline Push #2 (`BROKEN`: TCP/179 Drop -> Catch -> Explain -> Rollback)
- `git_push.log` — Complete push transcript covering pre-snapshot (`23/23`), broken deploy, post-change failure (`10/23` pass, `13` fail), `qwen4-35b-a3b` explanation, auto-rollback to `c7fc379b`, and recovery assurance (`23/23`).
- `change.diff` — Unified diff introducing `vyos-r2` `firewall ipv4 input filter` rules 5 and 6 dropping TCP port 179 before rule 10.
- `result.json` — Pipeline run summary (`status: "ROLLED_BACK"`, `post_robot_rc: 13`, `explainer_rc: 0`, `rollback_rc: 0`, `rollback_robot_rc: 0`).
- `llm_explanation.md` — Verbatim advisory-only plain-English failure explanation from `qwen4-35b-a3b` (`42.23s`).
- `post_output.xml` — Failing post-change Robot XML (`10 passed, 13 failed`) read by `assurance/explainer.py`.
- `post_report.html` — Failing post-change Robot HTML report (`10 passed, 13 failed`).
- `rollback_output.xml` — Post-rollback recovery Robot XML (`23/23 PASS`).
- `rollback_report.html` — Post-rollback recovery Robot HTML report (`23/23 PASS`).

### `05_fixed_push/` — CI Pipeline Push #3 (`FIXED`: Rules 5 & 6 Removed)
- `git_push.log` — Fast-forward `git push origin main` (`5a3288a2 -> 8176b19a`) passing pre- and post-change Robot assurance (`23/23 PASS`).
- `change.diff` — Unified diff removing firewall rules 5 and 6 while keeping rule 20 and the `GOOD` BGP changes.
- `result.json` — Pipeline run summary (`status: "PASS"`, `last_good_rev_after: 8176b19a...`).
- `post_report.html` — Post-change Robot Framework HTML report (`23/23 PASS`).

### `06_rollback_baseline/` — Manual Rollback to Baseline & Health Verification
- `rollback.log` — Full transcript of `devices/rollback.py --target baseline`, post-rollback Robot verification, live BGP/route check, and `ci/setup_ci_repo.sh --force` clean re-seed.
- `robot_stdout.txt` — Post-rollback Robot Framework console summary (`23 tests, 23 passed, 0 failed`).
- `report.html` — Post-rollback Robot Framework HTML report (`23/23 PASS`).
- `verify_state.txt` — Live `frr-core` BGP summary (`PfxRcd=2`, `Desc: N/A`), `vyos-r1` `10.255.0.33/32` removal (`% Network not in table`), `demo-lab` `free -h` (`6.1Gi` used / `9.5Gi` available), and GNS3 `8/8` nodes started.
