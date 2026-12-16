# Live End-to-End Verification — Observed Results

- **Date (UTC)**: `2026-12-16` (`13:00:09Z` – `13:14:00Z`)
- **Environment**: Live Hyper-V guest `demo-lab` (Ubuntu 24.04, GNS3 2.2.63, 8/8 real nodes running) -> `ci` (`192.168.122.66` / `10.20.0.50`) -> live `vyos-r1` (`10.20.0.1`), `frr-core` (`10.12.0.2`), `vyos-r2` (`10.23.0.2`), `client1` (`10.20.0.10`)
- **LLM Model**: `qwen4-35b-a3b` (`chat_template_kwargs: {"enable_thinking": false}`, endpoint & key loaded from `.env` mode `600`, redacted everywhere)
- **Test Harness Scripts**:
  - `tests/run_live_e2e.sh`
  - `tests/test_linter_and_llm.py`
- **Secret Redaction Audit**: **PASS** (`42` captured files under `tests/results/` scanned against in-memory `.env` tokens — `0` leaks)

---

## Executive Summary

| Test | Scope | Result | Key Observed Evidence |
|---|---|---|---|
| **Test 1A** | `assurance/linter.py` + `robot --dryrun` negative & positive validation | **PASS** | 5/5 defective suites rejected (`invented_keyword`, `wrong_arg_count`, `invalid_library`, `invalid_device`, `empty_test_case` + dryrun unrecognized section); committed `assurance/suites/` 3/3 suites (23 tests) PASS (`rc=0`) |
| **Test 1B** | Live unguided `qwen4-35b-a3b` probe (no `NetKeywords.py` libdoc) | **PASS (caught)** | `66.44s`, `prompt=1034 / completion=2400 / total=3434`, `finish_reason=length`; tooling caught **59 issues** (`9` linter + `50` `robot --dryrun`, `dryrun_rc=3`) |
| **Test 1C** | Live libdoc-guided `assurance/suitegen.py` (`n` reject + `y` approve to scratch dir) | **PASS** | Reject (`n`): `rc=2`, `1` round, `27.79s`, `0` files written (`DECLINED`); Approve (`y`): `rc=0`, `1` round, `27.68s`, `3` suites / `23` tests written (`APPROVED`), `0` errors |
| **Test 2** | Baseline live Robot Framework assurance run | **PASS** | `23/23 PASS` (`01_routing` 14/14, `02_reachability` 6/6, `03_management` 3/3), light-theme `report.html` + `log.html` generated |
| **Test 3** | CI Pipeline Push #1 (`GOOD`: BGP description + `10.255.0.33/32`) | **PASS** | `c57a225a -> c7fc379b`, `status=PASS`, pre `23/23`, post `23/23`, `frr-core PfxRcd=3` (`Description: eBGP peer to vyos-r2 AS65002`), `vyos-r1` learned `10.255.0.33/32` via OSPF (`* 10.12.0.2, via eth1`) |
| **Test 4** | CI Pipeline Push #2 (`BROKEN`: `vyos-r2` drops TCP 179 -> Catch -> LLM Explain -> Auto-Rollback -> Recovery) | **PASS** | `c7fc379b -> 5a3288a2`, `status=ROLLED_BACK`: pre `23/23 PASS` -> post **`10 passed, 13 failed`** (`rc=13`) -> LLM explained in `42.23s` (`prompt=5555 / completion=953 / total=6508`) -> auto-rollback to `c7fc379b` (`PfxRcd=3`) -> recovery **`23/23 PASS`** (`last_good_rev` preserved at `c7fc379b`) |
| **Test 5** | CI Pipeline Push #3 (`FIXED`: removes rules 5 & 6, keeps rule 20 + good changes) | **PASS** | `5a3288a2 -> 8176b19a` (no force-push), `status=PASS`, pre `23/23`, post **`23/23 PASS`**, `last_good_rev` updated to `8176b19a` |
| **Test 6** | Manual rollback to baseline + clean CI reset + GNS3/RAM check | **PASS** | `rollback.py --target baseline` -> `23/23 PASS`, `frr-core PfxRcd=2`, `vyos-r1` `10.255.0.33/32` = `% Network not in table`, `setup_ci_repo.sh --force` seeded clean `main` `35aff6d0`, GNS3 `8/8` nodes started, RAM `6.1Gi / 15Gi` used (`9.5Gi` available) |

---

## Test 1 — Tooling-as-Judge & Honest LLM Evaluation

- **Command executed on `ci`**:
  ```bash
  /home/netops/rf-lab/.venv/bin/python /home/netops/rf-lab/tests/test_linter_and_llm.py \
      --results-dir /tmp/rf-e2e-results/test1 \
      --scratch-dir /tmp/rf-test1-scratch
  ```
- **Exit code**: `0` (`overall_passed: true`)
- **LLM health check**: `status=ok`, `model=qwen4-35b-a3b`, `available=['qwen4-35b-a3b']`, `elapsed=0.55s`
- **Artifacts**:
  - `tests/results/01_suitegen_and_linter.log`
  - `tests/results/llm_eval.json`
  - `tests/results/unguided_suite.robot`
  - `tests/results/suitegen_reject_log.json`
  - `tests/results/suitegen_approve_log.json`
  - `tests/results/suitegen_approved_suites/{01_routing.robot,02_reachability.robot,03_management.robot}`

### 1A. Deterministic Negative & Positive Validation (`assurance/linter.py` + `robot --dryrun`)

| Synthetic Defect File | Expected Defect | CLI Exit Code | `dryrun_rc` | Caught Categories & Exact Errors |
|---|---|---:|---:|---|
| `01_invented_keyword.robot` | Invented keyword | `1` | `1` | `['invented_keyword']`: `Unknown/invented keyword 'Verify BGP Session Is Healthy'`; dryrun: `No keyword with name 'Verify BGP Session Is Healthy' found.` |
| `02_wrong_arg_count.robot` | Missing & extra args | `1` | `2` | `['wrong_arg_count']`: missing `['peer_ip', 'min_prefixes']` (got 1 of 3); too many args for `OSPF Neighbor Should Be Full` (got 3 of 2); dryrun caught both |
| `03_invalid_library.robot` | Disallowed library | `1` | `0` | `['invalid_library']`: `Library 'SSHLibrary' is not allowed`; dryrun stderr: `ModuleNotFoundError: No module named 'SSHLibrary'` |
| `04_invalid_device.robot` | Unknown inventory device | `1` | `0` | `['invalid_device']`: `Unknown device 'vyos-r99' in 'OSPF Neighbor Should Be Full'. Valid devices: client1, frr-core, vyos-r1, vyos-r2.` (proves why libdoc+inventory AST linting catches errors `robot --dryrun` alone misses!) |
| `05_syntax_and_dryrun_error.robot` | Unrecognized section + empty test | `1` | `1` | `['empty_test_case']` + dryrun: `Unrecognized section header '*** Unknown Section ***'` and `Empty Test Case Should Fail Dryrun | FAIL |` |

- **Positive check on committed `assurance/suites/`**: `rc=0`, `3` suites (`01_routing.robot`: 14 tests, `02_reachability.robot`: 6 tests, `03_management.robot`: 3 tests = **23 tests total**), `0` linter issues, `dryrun_rc=0`.

### 1B. Live Unguided Probe (`qwen4-35b-a3b` WITHOUT `NetKeywords.py` libdoc)

- **Metrics**: `elapsed=66.44s`, `attempts=1`, `finish_reason="length"`, `prompt_tokens=1034`, `completion_tokens=2400`, `total_tokens=3434`
- **Tooling Verdict**: **REJECTED** (`passed=false`, `tests_parsed=3`, `linter_issues=9`, `dryrun_rc=3`, `dryrun_errors=50`, **59 total issues caught**).
- **Real mistakes observed from `qwen4-35b-a3b` without libdoc constraints**:
  - `invalid_library` (4): imported `SSHLibrary` (not even installed in the venv -> `ModuleNotFoundError`), `String`, `Collections`, and `OperatingSystem`.
  - `missing_library` (1): failed to import `../NetKeywords.py`.
  - `disallowed_user_keyword` (1): wrote ~160 lines of custom `*** Keywords ***` shell-scraping wrappers using deprecated Robot 6 `[Return]` syntax (3 Robot 7 deprecation warnings in `--dryrun`).
  - `invented_keyword` (2): called `Wait For OSPF Neighbor Full` twice instead of `OSPF Neighbor Should Be Full`.
  - `empty_test_case` (1): hit the `2400`-token cap mid-file and truncated inside test case `eBGP Session FRR Core To` with zero keyword calls (omitting 20 of the 23 required checks!).
  - `dryrun_error` (50): missing `SSHLibrary`, undefined `Open Connection` / `Close All Connections`, and wrong arg count (`Keyword 'Execute Command' expected 1 argument, got 3`).

### 1C. Live Libdoc-Guided `assurance/suitegen.py` (with Human Approval Gate)

| Run | Stdin | Exit Code | Rounds | Latency (s) | Tokens (`prompt`/`completion`/`total`) | Mistakes Caught | Human Approval | Files Written |
|---|---|---:|---:|---:|---|---:|---|---|
| **Reject run** | `n\n` | `2` | `1` | `27.79` | `1916 / 1090 / 3006` (`cached=1912`) | `0` | `false` (`[y/N]: ` -> `DECLINED`) | `[]` (`0` files) |
| **Approve run** | `y\n` | `0` | `1` | `27.68` | `1916 / 1090 / 3006` (`cached=1912`) | `0` | `true` (`[y/N]: ` -> `APPROVED`) | `01_routing.robot` (14), `02_reachability.robot` (6), `03_management.robot` (3) — post-lint `rc=0`, `23` tests |

- Committed `assurance/suites/` and `assurance/suitegen_log.json` were untouched (both runs targeted `/tmp/rf-test1-scratch/`).

---

## Test 2 — Baseline Live Robot Assurance Run

- **Command executed on `ci`**:
  ```bash
  /home/netops/rf-lab/.venv/bin/robot --consolecolors off --consolewidth 100 \
      --pythonpath /home/netops/rf-lab/assurance \
      --outputdir /tmp/rf-baseline \
      /home/netops/rf-lab/assurance/suites
  ```
- **Exit code**: `0`
- **Result**: **`23 tests, 23 passed, 0 failed`**
  - `Suites.01 Routing`: `14 tests, 14 passed, 0 failed`
  - `Suites.02 Reachability`: `6 tests, 6 passed, 0 failed`
  - `Suites.03 Management`: `3 tests, 3 passed, 0 failed`
- **Artifacts**: `tests/results/baseline/{02_baseline_robot.log,output.xml,report.html,log.html}` (Robot Framework 7 light-theme HTML reports verified).

---

## Test 3 — CI Pipeline Push #1 (`GOOD` Change)

- **Commit**: `c57a225ad8fcfda17d6da04f005e575f72bc9261 -> c7fc379b1f32398948a017b5caac7d438c702920`
- **Commit message**: `Add BGP neighbor descriptions and loopback 10.255.0.33/32`
- **Run directory on `ci`**: `/srv/deploy/runs/20261216-130251-c7fc379b`
- **Pipeline `result.json`**:
  - `status`: `"PASS"`
  - `pre_robot_rc`: `0` (`23/23 PASS`)
  - `deploy_rc`: `0` (`3` routers updated, 15s settle)
  - `post_robot_rc`: `0` (`23/23 PASS`)
  - `last_good_rev_after`: `c7fc379b1f32398948a017b5caac7d438c702920`
- **Live Router Proof (`tests/results/good_push/live_router_checks.log`)**:
  - `frr-core` (`show bgp ipv4 unicast summary`):
    ```text
    Neighbor        V         AS   MsgRcvd   MsgSent   TblVer  InQ OutQ  Up/Down State/PfxRcd   PfxSnt Desc
    10.23.0.2       4      65002        28        30        0    0    0 00:01:01            3        8 eBGP peer to
    ```
    (`PfxRcd` increased from `2` to **`3`**!)
  - `frr-core` (`show bgp neighbors 10.23.0.2`):
    ```text
    BGP neighbor is 10.23.0.2, remote AS 65002, local AS 65001, external link
     Description: eBGP peer to vyos-r2 AS65002
      BGP state = Established
    ```
  - `vyos-r1` (`show ip route 10.255.0.33/32`):
    ```text
    Routing entry for 10.255.0.33/32
      Known via "ospf", distance 110, metric 20, best
      Flags: Selected
      Status: Installed
      * 10.12.0.2, via eth1, weight 1
    ```
- **Artifacts**: `tests/results/good_push/{03_good_push.log,result.json,change.diff,live_router_checks.log,pre-robot/output.xml,post-robot/{output.xml,report.html,log.html}}`

---

## Test 4 — CI Pipeline Push #2 (`BROKEN` Change -> Catch -> LLM Explain -> Auto-Rollback -> Green Re-Run)

- **Commit**: `c7fc379b1f32398948a017b5caac7d438c702920 -> 5a3288a2f02fff1a94e8f78a737e8a12baa99181`
- **Commit message**: `Add strict WAN input rules on vyos-r2`
- **Run directory on `ci`**: `/srv/deploy/runs/20261216-130421-5a3288a2`
- **Pipeline `result.json`**:
  - `status`: `"ROLLED_BACK"`
  - `pre_robot_rc`: `0` (`23/23 PASS`)
  - `deploy_rc`: `0` (`vyos-r2` firewall rules 5 & 6 drop TCP port 179 before rule 10 `established/related`)
  - `post_robot_rc`: **`13`** (`23 tests, 10 passed, 13 failed`)
  - `explainer_rc`: `0` (`qwen4-35b-a3b`, `42.23s`, `prompt=5555 / completion=953 / total=6508`, read-only advisory)
  - `rollback_rc`: `0` (restored `/srv/deploy/last_good_snapshot` from `c7fc379b`, converged with `eBGP pfxRcd=3`)
  - `rollback_robot_rc`: `0` (`23/23 PASS`)
  - `last_good_rev_after`: preserved at `c7fc379b1f32398948a017b5caac7d438c702920` (allowing push #3 without force-push)

### Exact Failing Tests Caught in Step 3 (`10 passed, 13 failed`)

- **`Post-Change Assurance.01 Routing`** (`6 passed, 8 failed`):
  1. `eBGP Session frr-core With vyos-r2 Should Be Established With Min Prefixes` — `state=Connect, pfxRcd=0, expected >= 2`
  2. `eBGP Session vyos-r2 With frr-core Should Be Established With Min Prefixes` — `state=Connect; expected Established with >= 4 prefixes`
  3. `vyos-r1 Should Have Route To 10.255.0.3/32` — `% Network not in table`
  4. `vyos-r1 Should Have Route To 198.51.100.0/24` — `% Network not in table`
  5. `frr-core Should Have Route To 10.255.0.3/32` — `MISSING from frr-core routing table`
  6. `frr-core Should Have Route To 198.51.100.0/24` — `MISSING from frr-core routing table`
  7. `vyos-r2 Should Have Route To 10.255.0.1/32` — `% Network not in table`
  8. `vyos-r2 Should Have Route To 10.255.0.2/32` — `% Network not in table`
- **`Post-Change Assurance.02 Reachability`** (`1 passed, 5 failed`):
  9. `vyos-r1 Should Ping vyos-r2 Loopback` — `/bin/ping: connect: Network is unreachable`
  10. `vyos-r2 Should Ping vyos-r1 Loopback` — `/bin/ping: connect: Network is unreachable`
  11. `vyos-r2 Should Ping frr-core Loopback` — `/bin/ping: connect: Network is unreachable`
  12. `client1 Should Ping Far-side LAN Gateway` — `3 transmitted, 0 received, 100.0% packet loss` (`From 10.20.0.1 Destination Net Unreachable`)
  13. `client1 Should Ping vyos-r2 Loopback` — `3 transmitted, 0 received, 100.0% packet loss`
- **`Post-Change Assurance.03 Management`** (`3 passed, 0 failed`): SSH stayed listening strictly on management interfaces on all 3 routers, keeping rollback access intact.

### Step 4 LLM Failure Explanation (`qwen4-35b-a3b`, `42.23s`, read-only)

- Saved verbatim in `tests/results/broken_push/llm_explanation.md` and `tests/results/broken_push/llm_explanation.json`.
- Correctly identified all 6 broken intent groups, pinpointed `vyos-r2` `firewall ipv4 input filter` rules 5 and 6 dropping TCP 179 before rule 10, correctly noted that the `vyos-r1` diff was comment-only, explicitly stated *"No automated fix is applied by the LLM"*, and proposed `delete firewall ipv4 input filter rule 5` and `delete firewall ipv4 input filter rule 6`.
- **Artifacts**: `tests/results/broken_push/{04_broken_push.log,result.json,change.diff,llm_explanation.md,llm_explanation.json,post-robot/{output.xml,report.html,log.html},rollback-robot/{output.xml,report.html,log.html}}`

---

## Test 5 — CI Pipeline Push #3 (`FIXED` Change)

- **Commit**: `5a3288a2f02fff1a94e8f78a737e8a12baa99181 -> 8176b19a3a39b6440836a2aea0c828777834f7da` (normal fast-forward push; no force-push needed)
- **Commit message**: `Fix vyos-r2 input firewall to allow BGP from frr-core`
- **Run directory on `ci`**: `/srv/deploy/runs/20261216-130720-8176b19a`
- **Pipeline `result.json`**:
  - `status`: `"PASS"`
  - `pre_robot_rc`: `0` (`23/23 PASS`)
  - `deploy_rc`: `0`
  - `post_robot_rc`: `0` (`23/23 PASS`)
  - `last_good_rev_before`: `c7fc379b1f32398948a017b5caac7d438c702920`
  - `last_good_rev_after`: `8176b19a3a39b6440836a2aea0c828777834f7da`
- **Artifacts**: `tests/results/fixed_push/{05_fixed_push.log,result.json,change.diff,post-robot/{output.xml,report.html,log.html}}`

---

## Test 6 — Manual Rollback to Baseline + Clean CI Reset + Health Check

- **Commands executed on `ci`**:
  1. `/home/netops/rf-lab/.venv/bin/python /home/netops/rf-lab/devices/rollback.py --target baseline` -> `rc=0`, converged with `eBGP pfxRcd=2`, `OSPF Full/DR`.
  2. `/home/netops/rf-lab/.venv/bin/robot --consolecolors off --consolewidth 100 --pythonpath /home/netops/rf-lab/assurance --outputdir /tmp/rf-post-rollback /home/netops/rf-lab/assurance/suites` -> **`23 tests, 23 passed, 0 failed`**.
  3. Live baseline verification:
     - `frr-core` (`show bgp ipv4 unicast summary`): `10.23.0.2  4  65002 ... State/PfxRcd = 2, PfxSnt = 7, Desc = N/A`
     - `vyos-r1` (`show ip route 10.255.0.33/32`): `% Network not in table`
  4. `/home/netops/rf-lab/ci/setup_ci_repo.sh --force` -> cleanly re-seeded `/srv/git/netops.git`, `/home/netops/netops-work`, `/srv/deploy/last_good_rev` = `35aff6d008867899a8ff07f0850a4d3d383875bf`, and `/srv/deploy/last_good_snapshot`.
- **GNS3 & Guest RAM Health (`tests/results/rollback_baseline/gns3_and_ram.log`)**:
  - Project `robot-scrapli-qwen-assurance` (`d07c2a77-9c93-4457-9b66-2ade13ecaa7a`): `status=opened`, **`8/8` nodes `started`** (`ci`, `client1`, `far-sw1`, `frr-core`, `nat0`, `ovs-br1`, `vyos-r1`, `vyos-r2`).
  - `demo-lab` RAM (`free -h`): `15Gi` total, **`6.1Gi` used**, `8.9Gi` buff/cache, **`9.5Gi` available**, `0B` swap used.
- **Artifacts**: `tests/results/rollback_baseline/{06_rollback_and_reset.log,gns3_and_ram.log,output.xml,report.html,log.html}`

---

## Honest Assessment: What `qwen4-35b-a3b` Got Right and Wrong

1. **Without deterministic libdoc guardrails (Test 1B — Unguided)**:
   - **Got right**: Recognized the 4 devices, IPs, router IDs, and structure of Robot Framework sections (`*** Settings ***`, `*** Variables ***`, `*** Keywords ***`, `*** Test Cases ***`).
   - **Got wrong**: Hallucinated non-existent/disallowed libraries (`SSHLibrary`, `String`, `Collections`, `OperatingSystem`), invented custom keywords (`Wait For OSPF Neighbor Full`, `Open Connection`), used deprecated Robot 6 `[Return]` syntax, passed wrong argument counts to `Execute Command` (3 vs 1), burned all `2400` completion tokens on boilerplate wrapper code, and truncated mid-test-case after only 3 test cases. Deterministic tooling (`assurance/linter.py` + `robot --dryrun`) caught all **59 issues** immediately.
2. **With deterministic libdoc guardrails (Test 1C — Guided `suitegen.py`)**:
   - **Got right**: On Round 1 (`~27.7s`, `1090` completion tokens), emitted all 3 suites with exact `NetKeywords.py` keyword names, exact argument counts, valid inventory devices only, all 23 intents covered, and `0` linter/`--dryrun` errors.
   - **Why tooling still matters**: Test 1A proved that even if the model hallucinates an invalid device (`vyos-r99`) — which `robot --dryrun` alone exits `0` on — our AST+inventory linter catches it before any human review or commit.
3. **Failure Explanation on Broken Push (Test 4 — `explainer.py`)**:
   - **Got right**: In `42.23s`, mapped all 13 Robot failures back to the exact broken intents, isolated `vyos-r2` firewall rules 5 & 6 dropping TCP 179 before rule 10, correctly ignored the comment-only `vyos-r1` diff, respected the read-only boundary, and gave the exact VyOS `delete firewall ipv4 input filter rule 5 / rule 6` commands.
   - **Minor imprecision (honest nuance)**: In the closing paragraph, the model credited rule 10 (`state established/related`) for permitting BGP sessions after removing rules 5 & 6; in reality, rule 10 permits established/related return packets while **rule 20** (outside the diff hunk context) explicitly allows new inbound TCP/179 from `10.23.0.1` — a textbook reminder that LLMs only see what is in the diff context and should remain advisory-only while deterministic Robot + rollback stay in charge.
