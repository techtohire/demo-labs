# Prompts Given to Open Interpreter

All prompts below were executed by `lab/run_tasks.py` against local Ollama `qwen3:8b` (`ollama_chat/qwen3:8b`, `http://127.0.0.1:11434`, `think=False`, `temperature=0`, `max_tokens=640`, `MAX_LLM_CALLS_PER_TASK=3`) inside the unprivileged `oi-sandbox` directory.

All target files are fictional RFC 5737 TEST-NET NetOps fixtures (`lab/fixtures/`).

---

## Shared System Message

Applied to every task in `lab/run_tasks.py`:

```text
/no_think
You are Open Interpreter in an isolated local NetOps lab sandbox. All files are fictional RFC 5737 test fixtures. Work ONLY in the current directory. Write ONE short, clean ```python code block to complete and print the verified result, then reply with a brief 3-line summary based only on the printed output.
```

---

## Task 1 — Fix Lab Resolver Config (`resolv.lab.conf`)

- **Task ID:** `task1_resolv`
- **Context:** `resolv.lab.conf` contains 3 intentional defects: a typo (`namserver 192.0.2.53`), a duplicate (`nameserver 198.51.100.53` listed twice), and an invalid IP (`nameserver 203.0.113.999`), alongside valid `domain`, `search`, `options`, and comment lines.
- **Exact prompt:**
  ```text
  Write a short Python script using open() and ipaddress.ip_address() to fix resolv.lab.conf in place: 1) fix typo 'namserver' to 'nameserver', 2) remove duplicate 'nameserver' lines, 3) drop any 'nameserver' line whose IP is invalid (do not substitute a new IP), 4) keep comments, domain, search, and options lines intact. Print the final resolv.lab.conf.
  ```
- **Observed timings (`evidence/run_report.json`):**
  - LLM call #1 (code generation): `44.25s` (`199` stream chunks)
  - LLM call #2 (summary reply): `16.60s` (`40` stream chunks)
  - LLM wall-clock total: `60.85s`
  - Task wall-clock total: `63.24s`
- **Observed outcome:** Removed duplicate `198.51.100.53`, dropped invalid `203.0.113.999`, and preserved comments/`domain`/`search`/`options`. However, `qwen3:8b` wrote `elif line == 'namserver':` instead of checking `startswith('namserver ')`, silently dropping `192.0.2.53`, and omitted `print()` while still reporting *"We are done."*

---

## Task 2 — Summarize Routing Table (`routes.json`)

- **Task ID:** `task2_routes`
- **Context:** `routes.json` represents a fictional routing table for `rtr-edge-01.lab.example` (`main` table) with 7 RFC 5737 routes across `eth0`, `eth1`, and `wg0` using `connected`, `static`, `ospf`, and `bgp`.
- **Exact prompt:**
  ```text
  Write a short Python script to read routes.json (JSON object with top-level key 'routes', a list of route dicts). Compute total routes, counts by 'interface', counts by 'protocol', min and max 'metric', and the max-metric route's destination, next_hop, interface, and protocol. Write the summary to routes_summary.txt and print it.
  ```
- **Observed timings (`evidence/run_report.json`):**
  - LLM call #1 (code generation): `76.10s` (`396` stream chunks)
  - LLM call #2 (summary reply): `64.73s` (`210` stream chunks)
  - LLM wall-clock total: `140.83s`
  - Task wall-clock total: `141.35s`
- **Observed outcome:** 100% accurate (`evidence/routes_summary.txt`). Reported 7 routes (`eth0: 3`, `eth1: 2`, `wg0: 2`; `connected: 2`, `static: 2`, `ospf: 2`, `bgp: 1`; min metric `10`, max metric `250` for `203.0.113.64/26` via `203.0.113.1` on `wg0`, `bgp`).

---

## Task 3 — Find Duplicate Subnet Allocation (`subnets.json`)

- **Task ID:** `task3_subnets`
- **Context:** `subnets.json` contains 8 fictional RFC 5737 subnet allocations across 7 unique CIDRs, with one intentional duplicate CIDR (`198.51.100.64/26`) shared by `alloc-05` and `alloc-07`.
- **Exact prompt:**
  ```text
  Write a short Python script to read subnets.json (JSON object with top-level key 'allocations', a list of dicts with keys id, site, vlan, name, cidr). Find any duplicate 'cidr' values, write the duplicate CIDR and each conflicting allocation's id, site, vlan, and name to duplicate_subnets.txt, and print it.
  ```
- **Observed timings (`evidence/run_report.json`):**
  - LLM call #1 (code generation): `55.02s` (`280` stream chunks)
  - LLM call #2 (summary reply): `46.28s` (`161` stream chunks)
  - LLM wall-clock total: `101.30s`
  - Task wall-clock total: `101.92s`
- **Observed outcome:** 100% accurate (`evidence/duplicate_subnets.txt`). Identified `198.51.100.64/26` on `alloc-05` (`site-alpha.lab.example`, `VLAN-210`, `app-workers`) and `alloc-07` (`site-beta.lab.example`, `VLAN-310`, `staging-web`).

---

## Overall Run Totals

- **Total tasks:** `3`
- **Total LLM calls:** `6`
- **Total LLM wall-clock:** `302.98s`
- **Total run wall-clock:** `306.51s`

---

## Archived Earlier Unassisted Run (Task 1 Only)

Preserved in `evidence/run1_report.json`, `evidence/run1_unassisted.log`, and `evidence/run1_resolv.lab.conf.corrupted` to document a real framework quirk encountered before specifying `open()`:

- **Prompt used in archived Run 1:**
  ```text
  Inspect resolv.lab.conf in the current directory using Python. Fix all defects in place (misspelled directive, duplicate nameserver, and invalid IP address), preserving valid domain, search, nameserver, and options lines. Print the final resolv.lab.conf and summarize the fixes in 4 lines or fewer.
  ```
- **Observed timings:** `64.03s` wall (`22.98s` + `37.48s` = `60.46s` LLM across 2 calls).
- **Observed quirk:** `qwen3:8b` used `fileinput.FileInput("resolv.lab.conf", inplace=True, backup='.bak')`, which redirected stdout into the file and caused Open Interpreter's own `##active_line6##` tracking markers to be written onto every line of `resolv.lab.conf`.
