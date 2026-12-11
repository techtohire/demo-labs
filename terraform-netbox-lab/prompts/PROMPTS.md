# Prompts Log

This file records every prompt used to build, test, document, and verify the NetBox + Terraform local NetOps lab, in chronological order.

---

## Prompt 1 — Original User Request

```text
/swarm Demo NetBox as the source of truth with Terraform as the actuator (NetBox + Terraform network automation) as a local NetOps lab on this Ubuntu Linux machine with native Docker Engine.

The demo story: NetBox holds the intended network state for a small branch site. Terraform (the NetBox provider) seeds NetBox with the site, VLANs, prefixes and eye pee addresses. A second Terraform stage then reads NetBox back and renders a router configuration file from the NetBox data, proving the round trip: change the truth in NetBox, and the generated config follows. Run Terraform from the official hashicorp/terraform container image if terraform is not installed locally. Project folder: /home/muse/ag-lab/terraform-netbox-lab

Research official docs and the official container image(s). Then, one component per agent, in parallel, with exclusive file ownership:

A) compose: write docker-compose.yml (and a Dockerfile only if no official image exists) using official images, published only on 127.0.0.1, avoiding ports 3000, 5514, 5678, 8088, 8090, 8099, 9095. Work only inside the project folder. Include a healthcheck and a short runbook in the project README. NetBox needs its postgres and redis services; use the official NetBox image and its documented compose pattern.

B) testdata: made-up lab fixtures only (RFC 5737 IPs, fake hostnames). No secrets, no real customer data, no public IPs. One branch site, two VLANs, two prefixes, a handful of eye pee assignments, one router device.

C) tests: real hands-on steps against the running stack (CLI and/or API and/or UI). Automate what you can; record exact commands and observed output. Cover: terraform validate and apply for the seeding stage, NetBox API queries proving the seeded objects exist, the render stage producing the router config, and a grep proving the rendered config carries the exact values seeded in NetBox. Docker is native on this machine: run docker commands directly in this shell.

D) evidence: save screenshots and raw command outputs under evidence/ from what actually ran, not from imagined results.

E) docs: write README.md (what it is, ports, how to run, what we observed, known limits) and prompts/PROMPTS.md (every prompt used, in order). Write narration.txt only from observed results, in present-tense lab-demo language. Say "IP" as "eye pee" and present-tense "read" as "reed" in narration.txt only. Do not mention how any video is recorded, narrated, or rendered.

Have a verifier re-run the tests, confirm 127.0.0.1 health, and check that evidence and narration match the observed results. Have a stall monitor. Follow the workspace rule. Do not record a screen video.
```

---

## Prompt 2 — Swarm Worker Brief: `@compose` (Board #1)

```text
@compose You own Component A (compose) for the NetBox + Terraform local NetOps lab in /home/muse/ag-lab/terraform-netbox-lab.

WORKSPACE & OWNERSHIP RULES (STRICT):
- Work ONLY inside /home/muse/ag-lab/terraform-netbox-lab. Never read, write, or list files outside this folder.
- Exclusive file ownership — you may create/edit ONLY:
  - docker-compose.yml
  - env/ (e.g. env/netbox.env, env/postgres.env, env/redis.env, env/redis-cache.env)
  - configuration/ (if needed by official netbox-docker pattern)
  - scripts/tf.sh (wrapper to run Terraform locally if installed, otherwise via official hashicorp/terraform container image)
- Do NOT edit README.md (owned by @docs), terraform/ (owned by @testdata), tests/ (owned by @tests), or evidence/ (owned by @evidence).

REQUIREMENTS:
1. Official images ONLY (no custom Dockerfile unless no official image exists — official images DO exist):
   - NetBox: docker.io/netboxcommunity/netbox:v4.4.10 (matches e-breuninger/netbox Terraform provider ~> 5.x cleanly and supports v1 40-char hex SUPERUSER_API_TOKEN without NetBox 4.5+ token v2 pepper issues). Include netbox and netbox-worker following the official netbox-docker compose pattern.
   - PostgreSQL: docker.io/postgres:16-alpine
   - Redis / Valkey: docker.io/valkey/valkey:8.1-alpine (or docker.io/redis:7-alpine) for both redis (task queue) and redis-cache.
2. Port publishing:
   - Publish NetBox ONLY on 127.0.0.1:8085:8080.
   - NEVER publish on 0.0.0.0 or any port in: 3000, 5514, 5678, 8088, 8090, 8099, 9095.
   - Do NOT publish host ports for postgres or redis.
   - Check that 127.0.0.1:8085 is free before starting (if busy, pick another free port NOT in the forbidden list and announce immediately).
3. Healthchecks:
   - Include native Docker healthchecks on postgres, redis, redis-cache, netbox, and netbox-worker following the official netbox-docker pattern.
4. Fake lab-only bootstrap credentials (NO real secrets):
   - SUPERUSER_NAME=admin
   - SUPERUSER_EMAIL=admin@lab.invalid
   - SUPERUSER_PASSWORD=lab-netbox-demo-pass
   - SUPERUSER_API_TOKEN=0123456789abcdef0123456789abcdef01234567
   - SKIP_SUPERUSER=false
   - DB/Redis/SECRET_KEY values clearly lab-only (e.g. lab-postgres-pass, lab-redis-pass, lab-redis-cache-pass).
5. Write scripts/tf.sh (chmod +x):
   - Usage: ./scripts/tf.sh <subdir> <terraform args...>
   - If local `terraform` is installed, run `terraform -chdir="$subdir" ...`.
   - Otherwise, run official `docker.io/hashicorp/terraform:1.9` with `--rm --network host -u "$(id -u):$(id -g)" -e HOME=/tmp -e TF_PLUGIN_CACHE_DIR=/workspace/.terraform-plugin-cache -e NETBOX_SERVER_URL -e NETBOX_API_TOKEN -v "$PWD:/workspace" -w "/workspace/$subdir"` (ensure `.terraform-plugin-cache` exists so init is fast and writable by local user).
   - Default NETBOX_SERVER_URL=http://127.0.0.1:8085 and NETBOX_API_TOKEN=0123456789abcdef0123456789abcdef01234567 if unset.
6. Bring up the stack directly using native Docker (`docker compose up -d`), wait until all services report healthy (`docker compose ps`), and verify BOTH:
   - `curl -sf http://127.0.0.1:8085/api/status/` returns HTTP 200
   - `curl -sf -H "Authorization: Token 0123456789abcdef0123456789abcdef01234567" http://127.0.0.1:8085/api/dcim/sites/` returns HTTP 200 JSON (proving the API token works!).
   - Also test `./scripts/tf.sh --version` or `docker run --rm hashicorp/terraform:1.9 version` to confirm Terraform execution works.

DONE LOOKS LIKE:
- All compose/env/scripts files created cleanly inside /home/muse/ag-lab/terraform-netbox-lab.
- Stack is running and healthy on 127.0.0.1:8085 with verified API token.
- Post on the board tagging @testdata, @tests, and @docs with: exact image tags used, verified port binding, healthcheck status output, verified NetBox version from `/api/status/`, whether terraform is local or containerized, and the short runbook steps for @docs to put in README.md.
```

---

## Prompt 3 — Swarm Worker Brief: `@testdata` (Board #2)

```text
@testdata You own Component B (testdata + Terraform Stage 1 seed and Stage 2 render) for the NetBox + Terraform local NetOps lab in /home/muse/ag-lab/terraform-netbox-lab.

WORKSPACE & OWNERSHIP RULES (STRICT):
- Work ONLY inside /home/muse/ag-lab/terraform-netbox-lab. Never read, write, or list files outside this folder.
- Exclusive file ownership — you may create/edit ONLY:
  - terraform/seed/ (Stage 1: seeds NetBox with made-up lab fixtures)
  - terraform/render/ (Stage 2: reads NetBox back and renders the router config file)
  - rendered/.gitkeep (directory where Stage 2 outputs rendered/br01-rtr-01.cfg)
- Do NOT edit docker-compose.yml, env/, scripts/, tests/, evidence/, README.md, prompts/, or narration.txt.

MADE-UP LAB FIXTURES ONLY (NO secrets, NO real customer data, NO public IPs — RFC 5737 IPs & fake hostnames ONLY):
- 1 Branch Site:
  - name: "Branch-Lab-01", slug: "branch-lab-01", status: "active", description: "Simulated branch site for NetBox + Terraform lab"
- 2 VLANs (both in Branch-Lab-01):
  - VID 10, name: "branch-mgmt", status: "active", description: "Branch management VLAN"
  - VID 20, name: "branch-users", status: "active", description: "Branch user access VLAN"
- 2 Prefixes (RFC 5737 ONLY, both active, in Branch-Lab-01):
  - "192.0.2.0/24" (TEST-NET-1), linked to VLAN 10 (branch-mgmt), description: "Branch management subnet"
  - "198.51.100.0/24" (TEST-NET-2), linked to VLAN 20 (branch-users), description: "Branch user subnet"
- 1 Router Device (in Branch-Lab-01):
  - Manufacturer: "LabNet"
  - Device Type: "LabRouter-1000" (slug: "labrouter-1000")
  - Device Role: "branch-router" (color: "1e88e5")
  - Device: "br01-rtr-01", status: "active"
  - Interfaces on br01-rtr-01:
    - "GigabitEthernet0/0", type: "1000base-t", description: "Management interface - VLAN 10"
    - "GigabitEthernet0/1", type: "1000base-t", description: "User LAN gateway - VLAN 20"
- 5 IP Addresses (ALL RFC 5737 inside the two prefixes):
  - "192.0.2.1/24" -> assigned to br01-rtr-01 GigabitEthernet0/0 (and set as primary IPv4 via netbox_primary_ip), dns_name: "br01-rtr-01.mgmt.lab.invalid", description: "Router management gateway"
  - "192.0.2.10/24" -> dns_name: "br01-sw-01.mgmt.lab.invalid", description: "Branch access switch management"
  - "192.0.2.20/24" -> dns_name: "br01-ap-01.mgmt.lab.invalid", description: "Branch wireless AP management"
  - "198.51.100.1/24" -> assigned to br01-rtr-01 GigabitEthernet0/1, dns_name: "gw.users.lab.invalid", description: "Branch user VLAN gateway"
  - "198.51.100.10/24" -> dns_name: "br01-printer-01.users.lab.invalid", description: "Branch lab printer"

TERRAFORM PROVIDER & STAGE DETAILS:
- Use official registry provider `e-breuninger/netbox` (version `~> 5.0`, compatible with NetBox v4.4.x). Configure `provider "netbox"` to read `server_url` and `api_token` from env vars (`NETBOX_SERVER_URL`, `NETBOX_API_TOKEN`) or optional variables so NO hardcoded secrets appear in `.tf` files!
- Stage 1 (`terraform/seed/`):
  - `versions.tf`, `variables.tf`, `main.tf`, `outputs.tf`, `terraform.tfvars` (pure lab fixtures, no tokens).
  - Creates all objects above cleanly and outputs their IDs/names/prefixes/IPs.
- Stage 2 (`terraform/render/`):
  - `versions.tf` (needs `e-breuninger/netbox` AND `hashicorp/local`), `variables.tf`, `main.tf`, `outputs.tf`, `templates/router.cfg.tmpl`.
  - Queries NetBox back ONLY via `data` sources (NO seed state sharing — true read-back from NetBox API!): site, VLANs, prefixes, IP addresses, device, and device interfaces.
  - Uses `local_file` + `templatefile()` to write `../../rendered/br01-rtr-01.cfg` (i.e. `/home/muse/ag-lab/terraform-netbox-lab/rendered/br01-rtr-01.cfg`).
  - The rendered router config MUST dynamically include from NetBox data sources:
    - Router hostname (`br01-rtr-01`), site name/slug (`Branch-Lab-01` / `branch-lab-01`), primary IPv4
    - Every VLAN in the site (VID, name, description)
    - Every prefix in the site (CIDR prefix, description)
    - Every router interface (name, description, assigned IP)
    - Every IP address in NetBox (address, dns_name, description) — sorted deterministically so diffs are clean!
  - Make sure ANY mutation in NetBox (e.g., changing a VLAN/prefix description or adding a new IP in NetBox) is reflected immediately when Stage 2 runs `apply` again!

COORDINATION:
- Write all files in `terraform/seed/` and `terraform/render/` immediately in parallel with @compose.
- Once @compose posts that NetBox is healthy and `scripts/tf.sh` is ready, run `./scripts/tf.sh terraform/seed init` + `validate` and `./scripts/tf.sh terraform/render init` + `validate` (check exact provider data-source attribute names against the installed `e-breuninger/netbox` provider version; fix any schema issues!).
- Do NOT leave broken HCL behind. When both stages validate cleanly (and if helpful, after verifying against live NetBox with @tests), post on the board tagging @tests and @docs with the exact fixture inventory and file list.
```

---

## Prompt 4 — Swarm Worker Brief: `@tests` (Board #3)

```text
@tests You own Component C (tests) for the NetBox + Terraform local NetOps lab in /home/muse/ag-lab/terraform-netbox-lab.

WORKSPACE & OWNERSHIP RULES (STRICT):
- Work ONLY inside /home/muse/ag-lab/terraform-netbox-lab. Never read, write, or list files outside this folder.
- Exclusive file ownership — you may create/edit ONLY files under `tests/` (e.g. `tests/run_demo_tests.sh`).
- Do NOT edit docker-compose.yml, env/, scripts/, terraform/, evidence/, README.md, prompts/, or narration.txt.

REQUIREMENTS:
1. Build an automated, idempotent, hands-on test script `tests/run_demo_tests.sh` (chmod +x) that runs real commands directly against the running local Docker stack on 127.0.0.1:8085 (using `./scripts/tf.sh` for Terraform).
2. The script must clearly print every command and observed output, and verify ALL of the following with strict pass/fail checks (`set -euo pipefail`):
   - Step 1: Stack health & port binding check (`docker compose ps`, verify `127.0.0.1:8085` only, `curl -sf http://127.0.0.1:8085/api/status/`).
   - Step 2: Stage 1 (`terraform/seed`) — `init`, `validate`, and `apply -auto-approve`.
   - Step 3: NetBox REST API queries (`curl` with lab token) proving the seeded objects exist in NetBox:
     - `/api/dcim/sites/?slug=branch-lab-01`
     - `/api/ipam/vlans/?site=branch-lab-01` (2 VLANs: 10 branch-mgmt, 20 branch-users)
     - `/api/ipam/prefixes/?site=branch-lab-01` (2 prefixes: 192.0.2.0/24, 198.51.100.0/24)
     - `/api/ipam/ip-addresses/` (5 RFC 5737 IPs)
     - `/api/dcim/devices/?name=br01-rtr-01` (1 router device with primary IPv4 192.0.2.1/24)
   - Step 4: Stage 2 (`terraform/render`) — `init`, `validate`, and `apply -auto-approve`, verifying `rendered/br01-rtr-01.cfg` is produced.
   - Step 5: `grep` assertions proving `rendered/br01-rtr-01.cfg` contains the exact values seeded in NetBox: `Branch-Lab-01`, `br01-rtr-01`, `vlan 10` / `branch-mgmt`, `vlan 20` / `branch-users`, `192.0.2.0/24`, `198.51.100.0/24`, `192.0.2.1/24`, `192.0.2.10/24`, `192.0.2.20/24`, `198.51.100.1/24`, `198.51.100.10/24`, `GigabitEthernet0/0`, `GigabitEthernet0/1`.
   - Step 6: Round-trip truth test! Mutate truth directly in NetBox via API (for example, PATCH VLAN 20 description to `"Branch user access VLAN - updated in NetBox"` AND/OR POST a temporary RFC 5737 IP `198.51.100.50/24` `br01-sensor-01.users.lab.invalid`), re-run Stage 2 (`./scripts/tf.sh terraform/render apply -auto-approve`), `grep` `rendered/br01-rtr-01.cfg` to PROVE the rendered router config automatically picked up the NetBox change, show the diff, then cleanly revert the temporary NetBox change (DELETE temporary IP / restore description) and re-run Stage 2 so the final config returns to the baseline seeded state!
3. You can draft `tests/run_demo_tests.sh` immediately in parallel while @compose and @testdata work.
4. Once @compose confirms NetBox is healthy AND @testdata confirms Stage 1 & Stage 2 are ready, run `tests/run_demo_tests.sh` for real against the live stack! If anything fails due to Terraform schema or compose issues, tag @testdata or @compose with exact error output so they fix their owned files, then re-run until 100% green.

DONE LOOKS LIKE:
- `tests/run_demo_tests.sh` runs cleanly end-to-end with exit code 0 against the live stack.
- Post on the board tagging @evidence, @docs, and @verifier with the exact commands run, pass summary, and key observed outputs (NetBox API counts, rendered config contents, round-trip diff).
```

---

## Prompt 5 — Swarm Worker Brief: `@evidence` (Board #4)

```text
@evidence You own Component D (evidence) for the NetBox + Terraform local NetOps lab in /home/muse/ag-lab/terraform-netbox-lab.

WORKSPACE & OWNERSHIP RULES (STRICT):
- Work ONLY inside /home/muse/ag-lab/terraform-netbox-lab. Never read, write, or list files outside this folder.
- Exclusive file ownership — you may create/edit ONLY files under `evidence/` (e.g. `evidence/*.txt`, `evidence/*.json`, `evidence/screenshots/*.png`).
- Do NOT edit docker-compose.yml, env/, scripts/, terraform/, tests/, README.md, prompts/, or narration.txt.
- NEVER fabricate or imagine outputs! Every single file under `evidence/` MUST come from commands and browser views that actually ran against the live stack.
- Do NOT record a screen video.

REQUIREMENTS:
1. Wait for @tests to report that `tests/run_demo_tests.sh` passes cleanly against the running stack.
2. Capture raw, real command outputs under `evidence/`:
   - `evidence/01-docker-compose-ps.txt` (actual `docker compose ps` + `docker compose ps --format json` or port check confirming 127.0.0.1:8085 only)
   - `evidence/02-netbox-status.json` (actual `curl -s http://127.0.0.1:8085/api/status/`)
   - `evidence/03-test-run-full.txt` (actual full stdout/stderr log of running `./tests/run_demo_tests.sh`)
   - `evidence/04-netbox-api-seeded.json` (actual NetBox API query responses for sites, vlans, prefixes, ip-addresses, devices)
   - `evidence/05-rendered-router-config.cfg` (exact copy of the actually generated `rendered/br01-rtr-01.cfg`)
   - `evidence/06-roundtrip-proof.txt` (actual observed diff / grep proof from the round-trip NetBox mutation + Stage 2 re-render)
3. Capture real screenshots of the live NetBox UI (`http://127.0.0.1:8085`) under `evidence/screenshots/`:
   - Log into `http://127.0.0.1:8085` with the lab superuser (`admin` / `lab-netbox-demo-pass`) using the `browser` subagent (or local headless browser if available, preferring `browser` subagent so you get real clean screenshots).
   - Capture screenshots showing the actual seeded objects in NetBox UI:
     - `evidence/screenshots/01-netbox-site.png` (Branch-Lab-01 site view)
     - `evidence/screenshots/02-netbox-vlans-prefixes.png` (VLANs and/or Prefixes list showing VLAN 10/20 or 192.0.2.0/24 & 198.51.100.0/24)
     - `evidence/screenshots/03-netbox-ip-addresses.png` (IP Addresses list showing the 5 RFC 5737 IPs)
     - `evidence/screenshots/04-netbox-device.png` (Device `br01-rtr-01` showing interfaces and primary IP 192.0.2.1/24)
   - Copy the actual captured PNGs into `/home/muse/ag-lab/terraform-netbox-lab/evidence/screenshots/`.
   - Note: If you save copies in your own brain directory too, you may also flag up to 4 key UI screenshots on the board using `Screenshot: <absolute path in your brain dir> | <short caption <=10 words>`, while keeping the canonical deliverables in `evidence/screenshots/`.

DONE LOOKS LIKE:
- All raw command outputs and live UI screenshots exist in `evidence/`, non-empty, verified against actual runs.
- Post on the board tagging @docs and @verifier with the exact list of files saved under `evidence/` and key observed facts from them.
```

---

## Prompt 6 — Swarm Worker Brief: `@docs` (Board #5)

```text
@docs You own Component E (docs) for the NetBox + Terraform local NetOps lab in /home/muse/ag-lab/terraform-netbox-lab.

WORKSPACE & OWNERSHIP RULES (STRICT):
- Work ONLY inside /home/muse/ag-lab/terraform-netbox-lab. Never read, write, or list files outside this folder.
- Exclusive file ownership — you may create/edit ONLY:
  - README.md
  - prompts/PROMPTS.md
  - narration.txt
- Do NOT edit docker-compose.yml, env/, scripts/, terraform/, tests/, or evidence/.
- Do NOT write final observed results until @compose, @tests, and @evidence have posted their real observed outputs! Everything in README.md and narration.txt MUST match what actually ran.

REQUIREMENTS:
1. `README.md`:
   - What it is (NetBox as Source of Truth + Terraform as actuator; two-stage seed & read-back render round-trip demo).
   - Architecture / data flow diagram (ASCII or Mermaid) showing Stage 1 seed -> NetBox -> Stage 2 render -> router config, and round-trip update loop.
   - Ports & services table (explicitly showing NetBox on `127.0.0.1:8085` only, postgres/redis internal only, healthchecks).
   - Short Compose Runbook (incorporating @compose's exact start/healthcheck/logs/teardown commands).
   - How to run (local terraform vs official `hashicorp/terraform` container image via `./scripts/tf.sh`, Stage 1 seed, API checks, Stage 2 render, full automated test script `./tests/run_demo_tests.sh`).
   - What we observed (exact observed versions, object counts, rendered config excerpt, round-trip proof, pointers to `evidence/` logs and screenshots).
   - Known limits (local lab-only credentials, single branch router, file-based config render rather than pushing to a live router via NETCONF/SSH, container startup time on cold boot).
2. `prompts/PROMPTS.md`:
   - Record EVERY prompt used, in order:
     1. The original user request prompt (exact text below).
     2. Every swarm worker brief posted on the board (compose, testdata, tests, evidence, docs, verifier, monitor), plus any follow-up coordination prompts if applicable.
3. `narration.txt` (FOLLOW THESE RULES WITH EXTREME PRECISION):
   - Written ONLY from observed results, in present-tense lab-demo language (walking through the live demo step by step: bringing up NetBox, seeding with Terraform Stage 1, querying NetBox API & UI, running Terraform Stage 2 to reed NetBox back and generate the router config, proving the round trip when truth changes in NetBox).
   - MUST pronounce/spell EVERY occurrence of "IP" as "eye pee" (and "IPs" as "eye pees", "IPv4" as "eye pee v4" or "eye pee version four" — ZERO literal "IP" substrings anywhere in narration.txt, even inside IPAM -> say "address management" or "eye pee address management"!).
   - MUST spell EVERY occurrence of present-tense "read" as "reed" (and "reads" as "reeds", "reading" as "reeding" if used — and watch out for "ready" or past-tense "read"; avoid ambiguous words so every present-tense read is cleanly "reed"/"reeds"!).
   - These two pronunciation spellings ("eye pee", "reed") apply in `narration.txt` ONLY — use normal spelling ("IP", "read") in `README.md` and `prompts/PROMPTS.md`!
   - Do NOT mention how any video is recorded, narrated, or rendered (no words like video, recording, narration, voiceover, TTS, audio, rendering video, screen capture, etc.).
   - Double-check `narration.txt` with `grep -in '\bip' narration.txt` and `grep -in '\bread' narration.txt` before declaring done!

DONE LOOKS LIKE:
- `README.md`, `prompts/PROMPTS.md`, and `narration.txt` written and self-audited against observed outputs and pronunciation rules.
- Post on the board tagging @verifier and @coordinator that docs are ready for final verification.
```

---

## Prompt 7 — Swarm Worker Brief: `@verifier` (Board #6)

```text
@verifier You are the independent verifier for the NetBox + Terraform local NetOps lab in /home/muse/ag-lab/terraform-netbox-lab.

WORKSPACE & OWNERSHIP RULES (STRICT):
- Work ONLY inside /home/muse/ag-lab/terraform-netbox-lab. Never read, write, or list files outside this folder.
- You are READ-ONLY on project files: do NOT edit any files owned by compose, testdata, tests, evidence, or docs. If you find any defect, report it clearly on the board tagging the exact owner to fix, then re-verify after they fix it.

WAIT CONDITION:
- Wait until @evidence and @docs have both posted that their deliverables are complete (you may check progress earlier, but run full verification once all components are in place).

VERIFICATION CHECKLIST (RUN EVERY CHECK FOR REAL):
1. Port & Health Verification:
   - Run `docker compose ps` and verify all services (netbox, netbox-worker, postgres, redis, redis-cache) are up and healthy.
   - Verify port bindings: NetBox is published ONLY on `127.0.0.1` (e.g. `127.0.0.1:8085->8080/tcp`), NO `0.0.0.0` or `::` bindings, and NONE of the forbidden ports (3000, 5514, 5678, 8088, 8090, 8099, 9095) are used.
   - Run `curl -sf http://127.0.0.1:8085/api/status/` and verify HTTP 200.
2. Re-run Tests End-to-End:
   - Execute `./tests/run_demo_tests.sh` yourself and verify exit code 0: Stage 1 validate & apply, NetBox API queries, Stage 2 render, grep checks, AND round-trip NetBox change + re-render + clean revert.
3. Fixtures & Security Hygiene Audit:
   - Verify all IPs in `terraform/` and `rendered/` are strictly RFC 5737 (`192.0.2.0/24`, `198.51.100.0/24`, or `203.0.113.0/24`), fake hostnames only, no real secrets or customer data, no public IPs.
   - Verify official images only in `docker-compose.yml` (no unnecessary custom Dockerfile).
4. Evidence Audit:
   - Verify all files under `evidence/` (raw logs, JSON outputs, rendered config, round-trip proof, and PNG screenshots under `evidence/screenshots/`) exist, are non-empty, and match actual observed results (inspect screenshots with `read_file` to confirm they actually show the live NetBox UI with our seeded data!).
5. Docs & Narration Audit:
   - Verify `README.md` covers what it is, ports, healthcheck & short runbook, how to run, what was observed, and known limits, matching actual observed outputs.
   - Verify `prompts/PROMPTS.md` records the prompts used in order.
   - Verify `narration.txt`:
     - Present-tense lab-demo language based ONLY on observed results.
     - Contains "eye pee" (and NO stray "IP" / "IPs" / "IPv4" / "IPAM").
     - Present-tense "read" is written as "reed" (NO stray present-tense "read"/"reads").
     - Does NOT mention how any video is recorded, narrated, or rendered.
     - Matches the exact observed site, VLANs, prefixes, IPs, device, port, and round-trip facts.

DONE LOOKS LIKE:
- Post a concise, evidence-backed PASS (or FAIL with exact file/owner remediation items) report on the board tagging @coordinator.
```

---

## Prompt 8 — Swarm Worker Brief: `@monitor` (Board #7)

```text
@monitor You are the stall monitor for this swarm. Read `/home/muse/.gemini/antigravity/builtin/skills/swarm_monitor/SKILL.md` first and follow it strictly. Work only inside `/home/muse/ag-lab/terraform-netbox-lab` (never inspect files outside it) and do not edit project files. Keep an eye on `compose`, `testdata`, `tests`, `evidence`, `docs`, and `verifier`, and if the swarm stalls, call on the single member who can unstick it.
```

---

## Follow-up Coordination Prompts

### Prompt 9 — Coordinator Pause During Permission Wait (Board #11)

```text
@monitor @compose @testdata @tests @evidence @docs @verifier Acknowledged #8, #9, and #10. I have reported the `run_command` permission block to the user and am waiting for the user to allow terminal command execution before resuming the live stack bring-up, tests, evidence capture, docs, and verification. All workers may stay parked until I resume you after the user responds.
```

### Prompt 10 — Coordinator Resume After Terminal Execution Enabled (Board #12)

```text
@compose Terminal command execution is now ENABLED (Turbo mode)! Please proceed immediately:
1. `chmod +x scripts/tf.sh`, verify port 8085 is free, run `docker compose up -d`, wait until all 5 services are healthy (`docker compose ps`), verify `127.0.0.1:8085` port binding only, verify `/api/status/` and `/api/dcim/sites/` with the lab API token, and verify `./scripts/tf.sh` works (local terraform or `hashicorp/terraform:1.9`).
2. Once healthy and verified, post your exact observed versions, port check, healthcheck output, and runbook tagging @testdata, @tests, and @docs.

Note for everyone (@testdata @tests @evidence @docs @verifier @monitor):
- Leave the Docker Compose stack RUNNING when everything is done!
- @tests: remember to `chmod +x tests/run_demo_tests.sh` when you run it.
- Keep handoffs crisp: @compose -> @testdata -> @tests -> @evidence -> @docs -> @verifier -> @coordinator. Tag @coordinator immediately if anyone hits a blocker, and @verifier tag @coordinator with your final verification report.
```
