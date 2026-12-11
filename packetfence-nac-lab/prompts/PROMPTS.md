# Prompts Used in This Lab

This file records the prompts used to research, build, test, capture evidence, document, narrate, and verify the PacketFence NAC lab in chronological order.

---

## 1. Original User Prompt (Verbatim)

```text
/swarm Test-drive PacketFence, the open-source network access control platform: node registration, 802.1X and MAB authentication, and role-based VLAN placement, as a local NetOps lab on this Ubuntu Linux machine with native Docker Engine.

The demo story: PacketFence is the best-known open-source NAC. Stand it up the official Docker way if the project publishes one (research the PacketFence documentation and project repositories first and use the official images or official compose files if they exist; if there is no viable official Docker route, build from the official packages inside a container and document exactly why, with evidence). Bring the platform up with its database, cache, and FreeRADIUS services, then prove the NAC actually works: the admin web interface answers on 127.0.0.1, a test user authenticates against PacketFence's RADIUS and gets an Access-Accept, a test node is registered and shows up in the node list with the role and VLAN the policy assigns, and the captive portal page loads. If a full switch-authenticator integration is not possible inside this machine, prove the RADIUS, portal, and registration paths with a local authenticator substitute (for example radtest or a container supplicant) and state that limit plainly in the README and narration — observed results only, never imagined ones. Project folder: /home/muse/ag-lab/packetfence-nac-lab

Research official docs and the official container image(s) first. Then, one component per agent, in parallel, with exclusive file ownership:

A) compose: write docker-compose.yml (and a Dockerfile only if no official image exists) using official images where they exist, published only on 127.0.0.1, avoiding ports 3000, 3001, 5514, 5678, 8088, 8090, 8099, 9095. Work only inside the project folder. Include healthchecks where the images support them and a short runbook in the project README. PacketFence is a multi-service platform; keep its services on a private compose network and publish only the admin and portal ports on 127.0.0.1.

B) testdata: made-up lab fixtures only (RFC 5737 IPs, fake hostnames, fake users and MAC addresses). No secrets, no real customer data, no public IPs. One test user, one registered node, one unregistered node, and the role-to-VLAN mapping the demo will prove.

C) tests: real hands-on steps against the running stack (CLI and/or API and/or UI). Automate what you can; record exact commands and observed output. Cover: services healthy, admin UI reachable, a RADIUS authentication that returns Access-Accept for the test user and Access-Reject for a wrong password, node registration visible through the admin API or pfcmd, and the captive portal answering. Docker is native on this machine: run docker commands directly in this shell.

D) evidence: save screenshots and raw command outputs under evidence/ from what actually ran, not from imagined results.

E) docs: write README.md (what it is, ports, how to run, what we observed, known limits — including an honest verdict on whether the official Docker route is production-shaped or a development convenience) and prompts/PROMPTS.md (every prompt used, in order). Write narration.txt only from observed results, in present-tense lab-demo language. Say "IP" as "eye pee" and present-tense "read" as "reed" in narration.txt only. Do not mention how any video is recorded, narrated, or rendered.

Have a verifier re-run the tests, confirm 127.0.0.1 health, and check that evidence and narration match the observed results. Have a stall monitor. Follow the workspace rule. Do not record a screen video.
```

---

## 2. Coordinator Worker Briefs (Chronological)

### 2.1 Board #1 — `@compose` (Docker Compose Stack & Runtime Configuration)

```text
@compose You own the Docker Compose stack and runtime configuration in /home/muse/ag-lab/packetfence-nac-lab (exclusive ownership: docker-compose.yml, Dockerfile* if needed, config/ or init/ scripts, .gitignore). Do NOT touch testdata/, tests/, evidence/, README.md, prompts/, or narration.txt.

RESEARCH FINDINGS ALREADY CONFIRMED:
- PacketFence latest release is v15.2.0 (github.com/inverse-inc/packetfence tag v15.2.0).
- PacketFence does NOT publish an official standalone docker-compose.yml. Its official docs (docs/installation/installation.asciidoc) prescribe installing the packetfence DEB/RPM on Debian 12 / RHEL 8, where systemd units launch individual official containers from ghcr.io/inverse-inc/packetfence/<service>:v15.2.0 using host bind mounts (/usr/local/pf/conf, /usr/local/pf/var/run, /var/lib/mysql) and host networking/iptables.
- HOWEVER, Inverse Inc. DOES publish official v15.2.0 images on GHCR (verified via docker manifest inspect): pfconfig, pfperl-api, api-frontend, httpd.admin_dispatcher, haproxy-admin, httpd.aaa, radiusd-auth, httpd.portal, haproxy-portal, pfcmd, pfdebian, fingerbank-db, pfqueue, pfcron.

YOUR GOAL:
Stand up a working, healthy PacketFence v15.2.0 local NAC lab in /home/muse/ag-lab/packetfence-nac-lab using the official ghcr.io/inverse-inc/packetfence/*:v15.2.0 images + official mariadb + official redis on a private Docker Compose network (pf-net), with healthchecks where supported.
- If a small init/bootstrap container (Dockerfile.init based on pfdebian:v15.2.0 or official v15.2.0 repo/package files) is needed to seed /usr/local/pf/conf, /usr/local/pf/raddb, MariaDB schema, self-signed TLS certs, and generated configs into shared Docker volumes so the official runtime containers work cleanly without host systemd/host networking, build that cleanly and document why.
- If you discover any official image truly cannot run without host systemd/dbus/iptables, record the exact error evidence and adapt cleanly (building from official PacketFence Debian 12 packages inside a container only if composing the official GHCR images proves unviable — and document exact evidence).
- STRICT PORT RULES:
  - Publish ONLY the Admin UI and Captive Portal ports on 127.0.0.1!
  - Target ports: Admin UI on 127.0.0.1:1443 (HTTPS) and Captive Portal on 127.0.0.1:8080 (HTTP) (and optionally 127.0.0.1:8443 HTTPS if portal serves HTTPS).
  - NEVER use ports: 3000, 3001, 5514, 5678, 8085, 8088, 8090, 8099, 9095.
  - Keep MariaDB, Redis, pfconfig, pfperl-api, api-frontend, httpd.aaa, and radiusd-auth strictly on the private compose network (no host port bindings).
- LAB FIXTURES CONTRACT (coordinate with @testdata):
  - Role-to-VLAN mapping: default=10, registration=20, isolation=30, corp-staff=100, guest=200.
  - Lab switch/NAS: 192.0.2.10 (sw-access-01.lab.example) AND also match the private compose subnet/localhost so radtest from inside the compose network (local authenticator substitute) triggers real PacketFence RADIUS policy evaluation via httpd.aaa! Lab RADIUS secret: LabRadiusSecret2026.
  - Test user: labuser1 / LabUserPass2026! (role corp-staff).
  - Admin login: admin / LabAdminPass2026!.
  - Registered node: 02:00:00:10:00:01 (ws-corp-01.lab.example, 192.0.2.101, owner labuser1, status reg, role corp-staff -> VLAN 100).
  - Unregistered node: 02:00:00:10:00:02 (guest-laptop-01.lab.example, 192.0.2.102, status unreg -> registration VLAN 20).
- BRING THE STACK UP using native docker compose in /home/muse/ag-lab/packetfence-nac-lab and verify before reporting done:
  1. All services running & healthy on private network; only 127.0.0.1 admin & portal ports published.
  2. Admin Web UI answers on https://127.0.0.1:1443 (and API login/nodes endpoint works).
  3. RADIUS auth against PacketFence's FreeRADIUS returns Access-Accept (ideally with Tunnel-Private-Group-Id / VLAN placement!) for labuser1 with correct password, Access-Reject for wrong password, and MAB/node lookup proves VLAN 100 for 02:00:00:10:00:01 vs registration VLAN 20 for 02:00:00:10:00:02.
  4. Registered node 02:00:00:10:00:01 is visible via admin API (/api/v1/nodes or /api/v1/node/02:00:00:10:00:01) and/or pfcmd with role corp-staff and VLAN 100.
  5. Captive portal answers on http://127.0.0.1:8080 (or https://127.0.0.1:8443).
- Post on the board as soon as the stack is up and verified, tagging @tests @evidence @docs with exact endpoints, credentials, container names, official Docker verdict details, and runbook commands for README.md.
```

### 2.2 Board #2 — `@testdata` (Lab Test Fixtures)

```text
@testdata You own the lab test fixtures in /home/muse/ag-lab/packetfence-nac-lab/testdata/ (exclusive ownership: everything inside testdata/). Do NOT touch docker-compose.yml, config/, tests/, evidence/, README.md, prompts/, or narration.txt.

YOUR GOAL:
Create clean, realistic, strictly made-up NetOps lab fixtures under /home/muse/ag-lab/packetfence-nac-lab/testdata/:
- ONLY RFC 5737 documentation IPs (192.0.2.0/24, 198.51.100.0/24, 203.0.113.0/24), locally-administered fake MAC addresses (02:00:00:...), fake .lab.example hostnames, and obviously fake lab-only test credentials. NO real secrets, NO real customer data, NO public IPs.
- Required fixtures matching our lab contract (align with @compose and @tests):
  1. Test user: labuser1 (password LabUserPass2026!, email labuser1@lab.example, role corp-staff, department NetOps-Lab).
  2. Registered node: MAC 02:00:00:10:00:01, hostname ws-corp-01.lab.example, IP 192.0.2.101, owner labuser1, status reg, role corp-staff, expected VLAN 100.
  3. Unregistered node: MAC 02:00:00:10:00:02, hostname guest-laptop-01.lab.example, IP 192.0.2.102, status unreg, expected role registration, expected VLAN 20.
  4. Role-to-VLAN mapping:
     - default -> VLAN 10
     - registration -> VLAN 20
     - isolation -> VLAN 30
     - corp-staff -> VLAN 100
     - guest -> VLAN 200
  5. Lab switch/authenticator fixture: sw-access-01.lab.example (IP 192.0.2.10, RADIUS lab shared secret LabRadiusSecret2026, roleMap=Y, VLAN enforcement).
- Deliver structured files in testdata/:
  - testdata/fixtures.json (machine-readable source of truth for tests & docs)
  - testdata/role-vlan-map.conf (PacketFence switch/role VLAN mapping reference)
  - testdata/seed-fixtures.sh (idempotent helper script or API/SQL seeding reference that @compose / @tests can invoke or source if needed)
  - testdata/README.md (concise inventory explaining every fixture and confirming RFC 5737 / zero real data).
- When done, post a concise summary on the board tagging @compose @tests @docs so everyone uses the exact same fixture values.
```

### 2.3 Board #3 — `@tests` (Automated Verification & Test Suite)

```text
@tests You own the automated verification & test suite in /home/muse/ag-lab/packetfence-nac-lab/tests/ (exclusive ownership: everything inside tests/). Do NOT touch docker-compose.yml, testdata/, evidence/, README.md, prompts/, or narration.txt.

YOUR GOAL:
Write and run real hands-on tests against the live PacketFence Docker Compose stack in /home/muse/ag-lab/packetfence-nac-lab/tests/run_tests.sh (and helper scripts if helpful).
- You can start scaffolding tests/run_tests.sh immediately using the fixture contract from @testdata (testdata/fixtures.json), then wait for @compose to confirm the live stack is up before executing and iterating until every test passes cleanly against the real running containers.
- Docker is native on this Ubuntu host: run docker / docker compose / curl commands directly in this shell.
- Your test suite MUST test and record exact commands + real observed output for ALL of the following:
  1. Services healthy: docker compose ps, container health status, and port binding verification (confirming ONLY admin & portal ports are published on 127.0.0.1 and NO forbidden ports 3000, 3001, 5514, 5678, 8085, 8088, 8090, 8099, 9095 are used; backend services strictly on private compose network).
  2. Admin Web UI reachable on https://127.0.0.1:1443 (HTTP status, HTML title/app shell check) AND Admin API authentication (/api/v1/login or API health/config check).
  3. RADIUS authentication via local authenticator substitute (radtest / radclient executed inside the private compose network against PacketFence's FreeRADIUS):
     a) Valid test user (labuser1 / LabUserPass2026!) -> returns Access-Accept (and check/record any Tunnel-Private-Group-Id / VLAN attributes!).
     b) Wrong password for labuser1 -> returns Access-Reject.
     c) MAB / node-based RADIUS authorization for registered node 02:00:00:10:00:01 -> Access-Accept with role-assigned VLAN 100 (Tunnel-Private-Group-Id = "100"), AND unregistered node 02:00:00:10:00:02 -> Access-Accept with registration VLAN 20 (Tunnel-Private-Group-Id = "20") (record exact real RADIUS reply attributes observed!).
  4. Node registration & role visibility: query PacketFence Admin API (/api/v1/nodes or /api/v1/node/02:00:00:10:00:01) AND/OR pfcmd (pfcmd node view 02:00:00:10:00:01) showing registered node 02:00:00:10:00:01 with status reg and role corp-staff (mapped to VLAN 100), plus unregistered node 02:00:00:10:00:02 with status unreg.
  5. Captive portal answering on 127.0.0.1 (http://127.0.0.1:8080 and/or https://127.0.0.1:8443): HTTP status and actual PacketFence portal HTML response.
- Make tests/run_tests.sh exit non-zero if any required assertion fails, and support an optional output dir or print clean, structured, parseable output so @evidence and @verifier can re-run it cleanly.
- Once tests pass 100% on the live stack, post exact results and commands on the board tagging @evidence @docs @verifier.
```

### 2.4 Board #4 — `@evidence` (Observed Raw Outputs & Live Screenshots)

```text
@evidence You own the evidence artifacts in /home/muse/ag-lab/packetfence-nac-lab/evidence/ (exclusive ownership: everything inside evidence/). Do NOT touch docker-compose.yml, testdata/, tests/, README.md, prompts/, or narration.txt.

YOUR GOAL:
Wait for @compose and @tests to bring up and verify the live PacketFence stack, then capture REAL observed raw command outputs AND REAL screenshots under /home/muse/ag-lab/packetfence-nac-lab/evidence/ — NEVER from imagined results!
- Raw command outputs to capture in evidence/ (by actually running the real commands against the live stack):
  - evidence/01-docker-compose-ps.txt (docker compose ps + port bindings check)
  - evidence/02-admin-ui-and-api.txt (curl to https://127.0.0.1:1443 + Admin API login & node query JSON)
  - evidence/03-radius-auth-and-mab.txt (exact radtest / radclient commands and raw outputs: Access-Accept for labuser1, Access-Reject for wrong password, MAB/VLAN reply attributes for registered 02:00:00:10:00:01 vs unregistered 02:00:00:10:02)
  - evidence/04-node-registration-pfcmd-api.txt (pfcmd and/or Admin API node list & node detail showing role and VLAN mapping)
  - evidence/05-captive-portal.txt (curl headers + HTML snippet from 127.0.0.1 captive portal)
  - evidence/06-full-test-run.txt (full run of tests/run_tests.sh with exit code 0)
- REAL SCREENSHOTS to capture in evidence/ (PNG files of the actual live pages served on 127.0.0.1):
  - evidence/admin-ui-login.png (PacketFence Admin UI at https://127.0.0.1:1443)
  - evidence/admin-ui-nodes.png (PacketFence Admin UI logged in showing Nodes list / registered node if login works in browser, or dashboard/status page)
  - evidence/captive-portal.png (PacketFence Captive Portal served on 127.0.0.1)
  - How to capture screenshots: you can use the browser subagent (invoke_subagent TypeName="browser", Model="flash") OR headless Firefox/Playwright/Chromium container (note: self-signed HTTPS on 127.0.0.1:1443 requires ignoring cert errors, which Playwright/Chromium --ignore-certificate-errors or browser subagent handles cleanly). Verify every PNG file is non-empty and visually inspect it (via read_file) to make sure it is NOT a blank page or cert error page!
  - Also save a copy of each key UI screenshot to your own <appData>/brain/<your conversation id>/ folder and flag it in your board post as:
    Screenshot: <absolute path> | what it shows, at most 10 words
    so the Swarm UI Overview displays a clean screenshot timeline!
- When all raw outputs and verified screenshots are saved, post an exact inventory on the board tagging @docs @verifier.
```

### 2.5 Board #5 — `@docs` (Documentation, Prompt Log, and Narration)

```text
@docs You own the documentation and narration in /home/muse/ag-lab/packetfence-nac-lab (exclusive ownership: README.md, prompts/PROMPTS.md, narration.txt). Do NOT touch docker-compose.yml, testdata/, tests/, or evidence/.

YOUR GOAL:
1. You may draft the skeleton of prompts/PROMPTS.md early, but DO NOT finalize README.md or narration.txt until @compose, @tests, and @evidence have posted REAL observed results! Every single fact, port, output, and claim MUST come strictly from observed results in this lab — NEVER imagined ones.
2. README.md must include:
   - What PacketFence is and the lab topology/architecture.
   - Official Docker research & honest verdict: document clearly what we found in github.com/inverse-inc/packetfence (v15.2.0) and official docs — no official standalone docker-compose.yml exists, official docs target Debian 12 / RHEL 8 host packages where systemd orchestrates ghcr.io/inverse-inc/packetfence/*:v15.2.0 containers — and give an HONEST verdict on whether the official Docker route is production-shaped or a development/packaging convenience (and explain our compose approach + exact evidence).
   - Published ports (strictly 127.0.0.1 admin & portal only; backend services on private network; avoided forbidden ports).
   - Short runbook: how to start, verify (tests/run_tests.sh), inspect nodes/RADIUS/portal, and tear down.
   - What we actually observed (summarizing real outputs from tests/ and evidence/, with links to evidence files).
   - Known limits: plainly state that full physical/virtual 802.1X switch-authenticator integration (CoA/VLAN switching on real L2 ports) is not possible on a single Docker host without an external switch/bridge, and that we proved the RADIUS, portal, and registration paths using a local authenticator substitute (radtest/radclient inside the compose network).
3. prompts/PROMPTS.md:
   - Record EVERY prompt used in order: the user's original prompt verbatim, followed by the coordinator's research and worker briefs in chronological order.
4. narration.txt:
   - Written ONLY from observed results, in present-tense lab-demo language (as if walking through the live terminal & browser demo).
   - STRICT PRONUNCIATION RULES (ONLY in narration.txt, NOT in README.md):
     - Write "IP" as "eye pee" (never "IP" standalone, including "IPs" -> "eye pees", "IPv4" -> "eye pee v4" or avoid).
     - Write present-tense "read" as "reed" (e.g., "we reed the output", "it reeds the policy"; past-tense "read" stays or avoid ambiguity).
   - State the local authenticator substitute limit plainly.
   - State the honest verdict on PacketFence's official Docker route plainly.
   - NEVER mention how any video is recorded, narrated, or rendered (no "in this video", "screen recording", "voiceover", "narrator", "rendered", etc.).
- When finalized after @evidence finishes, post on the board tagging @verifier and @coordinator.
```

### 2.6 Board #6 — `@verifier` (Independent End-to-End Verification)

```text
@verifier You are the independent VERIFIER for the PacketFence NAC lab in /home/muse/ag-lab/packetfence-nac-lab. You are STRICTLY READ-ONLY with respect to project files (do NOT edit or write any project files — report any defects back to the responsible owner on the board!).

WAIT UNTIL @compose, @testdata, @tests, @evidence, and @docs report ready, then perform a thorough end-to-end verification:
1. Re-run tests/run_tests.sh yourself directly against the running Docker Compose stack and confirm exit code 0 and every assertion passes live.
2. Verify 127.0.0.1 health and port bindings directly (docker compose ps, ss/docker port):
   - ONLY admin UI and captive portal ports are published, strictly bound to 127.0.0.1.
   - NONE of the forbidden ports (3000, 3001, 5514, 5678, 8085, 8088, 8090, 8099, 9095) are bound by this stack.
   - Backend services (MariaDB, Redis, pfconfig, FreeRADIUS, httpd.aaa, etc.) are strictly on the private compose network.
3. Verify testdata/ fixtures: RFC 5737 IPs only, fake hostnames/MACs/users only, zero real secrets or public IPs, includes 1 test user, 1 registered node, 1 unregistered node, and role-to-VLAN mapping.
4. Verify evidence/: every raw output file and PNG screenshot exists, is non-empty, visually inspect screenshots with read_file to confirm they show real rendered PacketFence UI/portal pages (no blank/error pages), and cross-check numbers/MACs/VLANs/ports against what you just observed live!
5. Verify README.md, prompts/PROMPTS.md, and narration.txt:
   - README.md accurately matches observed ports, commands, outputs, honest official Docker verdict, and local authenticator substitute limit.
   - prompts/PROMPTS.md has the prompts in order.
   - narration.txt uses ONLY observed facts, present-tense lab-demo language, says "eye pee" instead of "IP" (grep check!), says "reed" for present-tense "read" (grep check!), states the local authenticator substitute limit plainly, and NEVER mentions how any video is recorded, narrated, or rendered (grep check!).
6. If ANY check fails, post specific actionable findings tagging the owning worker and re-verify once fixed. Only post VERIFIED PASS when 100% of checks pass cleanly! Tag @coordinator when verified.
```

### 2.7 Board #7 — `@monitor` (Swarm Stall Monitor)

```text
@monitor You are the stall monitor for this swarm. Read /home/muse/.gemini/antigravity/builtin/skills/swarm_monitor/SKILL.md immediately and follow its instructions exactly. Do NOT edit any project files. Watch the swarm on a timer, detect stalls, and nudge the single member who can unstick progress if the whole swarm stalls.
```
