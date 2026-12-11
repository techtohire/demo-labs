# Session Prompts (Chronological Order)

This file records every prompt used during the session that built and verified the Ansible + FRRouting three-router OSPF lab, in chronological order.

---

## 1. Original User Request (`/swarm`)

```text
/swarm Demo Ansible drives FRRouting: OSPF for a three-router lab (Ansible + FRR network automation) as a local NetOps lab on this Ubuntu Linux machine with native Docker Engine.

The demo story: three FRRouting containers (official frrouting/frr image) run as routers R1, R2 and R3 on private Docker networks, starting from a minimal hand-off state. Ansible playbooks do all of the real configuration work: hostnames, interface eye pee addresses, and OSPF area 0 on every link and loopback. The proof is in the routers themselves: OSPF neighbors reach FULL, the remote loopbacks show up in every routing table, and traffic crosses the lab end to end. If Ansible is not installed locally, run it from a container built on the official python image with ansible pip-installed (a Dockerfile is allowed here because there is no official Ansible image). Project folder: /home/muse/ag-lab/ansible-frr-ospf-lab

Research official docs and the official container image(s). Then, one component per agent, in parallel, with exclusive file ownership:

A) compose: write docker-compose.yml (and a Dockerfile only if no official image exists) using official images. Work only inside the project folder. The routers talk over Docker networks; publish nothing on the host except, if you need one, a single management port on 127.0.0.1 avoiding ports 3000, 3001, 5514, 5678, 8088, 8090, 8099, 9095. Prefer docker exec for router access so the demo needs no published ports at all. Include a short runbook in the project README.

B) testdata: made-up lab fixtures only (RFC 5737 and RFC 1918 lab addressing, fake hostnames). No secrets, no real customer data, no public IPs. Three routers, two transit links, one loopback per router, OSPF area 0 everywhere.

C) tests: real hands-on steps against the running stack (CLI and/or API and/or UI). Automate what you can; record exact commands and observed output. Cover: the Ansible playbook run itself (syntax check, then apply), vtysh output proving OSPF neighbors in FULL state, routing tables containing the remote loopbacks, and an end-to-end ping between the far routers' loopbacks. Docker is native on this machine: run docker commands directly in this shell.

D) evidence: save screenshots and raw command outputs under evidence/ from what actually ran, not from imagined results.

E) docs: write README.md (what it is, ports, how to run, what we observed, known limits) and prompts/PROMPTS.md (every prompt used, in order). Write narration.txt only from observed results, in present-tense lab-demo language. Say "IP" as "eye pee" and present-tense "read" as "reed" in narration.txt only. Do not mention how any video is recorded, narrated, or rendered.

Have a verifier re-run the tests, confirm the OSPF adjacencies and routes independently, and check that evidence and narration match the observed results. Have a stall monitor. Follow the workspace rule. Do not record a screen video.
```

---

## 2. Coordinator Brief — Component A (`@compose`, Board #1)

```text
@compose You own Component A (`compose`) in `/home/muse/ag-lab/ansible-frr-ospf-lab`.

## Exclusive File Ownership
ONLY create/edit:
- `docker-compose.yml`
- `frr/daemons`
- `frr/vtysh.conf`
- `ansible/Dockerfile` (ONLY if `ansible-playbook` with `community.docker` is NOT installed locally on this machine)

Do NOT touch `README.md` (`@docs` owns it), `ansible/` playbooks/inventory/vars (`@testdata` owns them), `tests/` (`@tests` owns it), or `evidence/` (`@evidence` owns it). Stay strictly inside `/home/muse/ag-lab/ansible-frr-ospf-lab` (never inspect hidden agent dirs or paths outside the project).

## Architecture Contract
1. **Check local tooling first**: Run simple separate commands to check `docker --version`, `docker compose version`, and whether `ansible-playbook` + `community.docker` are installed locally.
   - If `ansible-playbook` (with `community.docker`) is NOT available locally, write `ansible/Dockerfile` based on official `python:3.12-slim` installing `ansible`, `community.docker` collection, and Docker CLI (`docker.io` or static docker client) so it can target FRR containers via `/var/run/docker.sock` and `docker exec` (zero published ports). Add an `ansible` service under `profiles: ["tools"]` in `docker-compose.yml` mounting `.:/work` and `/var/run/docker.sock:/var/run/docker.sock` with `working_dir: /work/ansible`.
   - If `ansible-playbook` + `community.docker` IS installed locally, do NOT create a Dockerfile.
2. **Official FRRouting image**: FRR's official image moved to `quay.io/frrouting/frr` (Docker Hub `frrouting/frr` stopped at v8.4.1). Verify pulling an official `quay.io/frrouting/frr` 10.x tag (or `frrouting/frr` if needed) and pin the exact working official tag in `docker-compose.yml`.
3. **Three FRR router containers** starting from a minimal hand-off state:
   - Services/containers: `r1` (`container_name: frr-r1`), `r2` (`container_name: frr-r2`), `r3` (`container_name: frr-r3`).
   - `cap_add: [NET_ADMIN, SYS_ADMIN, NET_RAW]`
   - `sysctls`: `net.ipv4.ip_forward: 1`, `net.ipv4.conf.all.rp_filter: 0`, `net.ipv4.conf.default.rp_filter: 0`
   - Read-only mounts: `./frr/daemons:/etc/frr/daemons:ro` and `./frr/vtysh.conf:/etc/frr/vtysh.conf:ro` (do NOT mount `frr.conf` so `write memory` works inside the container and routers start from a truly minimal hand-off state with no hostnames, no lab IPs, and no OSPF config).
   - `frr/daemons`: enable `zebra=yes`, `ospfd=yes`, `vtysh_enable=yes`, all other daemons `no`.
   - `frr/vtysh.conf`: `service integrated-vtysh-config`.
   - **Zero published ports on the host** (access is via `docker exec`).
4. **Two private internal Docker networks**:
   - `link_r1_r2`: `driver: bridge`, `internal: true`, IPAM subnet `172.31.12.0/24` (bootstrap IPs: `r1` = `172.31.12.11`, `r2` = `172.31.12.12`).
   - `link_r2_r3`: `driver: bridge`, `internal: true`, IPAM subnet `172.31.23.0/24` (bootstrap IPs: `r2` = `172.31.23.22`, `r3` = `172.31.23.23`).
   - On `r2`, set `priority: 200` on `link_r1_r2` (so it is deterministically `eth0`) and `priority: 100` on `link_r2_r3` (so it is deterministically `eth1`).
5. Validate `docker compose config` and smoke-test booting the routers (confirm `vtysh -c "show version"` works, `eth0`/`eth1` mapping on `frr-r2` matches `172.31.12.12` on `eth0` and `172.31.23.22` on `eth1`, and if you built the Ansible container, confirm `docker compose --profile tools build ansible` succeeds). Leave the stack cleanly up or report exact command to run Ansible.
6. Report back to `@coordinator`, `@testdata`, `@tests`, and `@docs` with:
   - Exact pinned image tag(s) & versions
   - Whether Ansible runs locally or via the `ansible` container (exact invocation command)
   - Verified `eth0`/`eth1` mapping on `frr-r1`, `frr-r2`, `frr-r3`
   - A concise runbook snippet for `@docs` to include in `README.md`.
```

---

## 3. Coordinator Brief — Component B (`@testdata`, Board #2)

```text
@testdata You own Component B (`testdata`) in `/home/muse/ag-lab/ansible-frr-ospf-lab`.

## Exclusive File Ownership
ONLY create/edit files under `ansible/` EXCEPT `ansible/Dockerfile` (which `@compose` owns if needed):
- `ansible/ansible.cfg`
- `ansible/inventory.yml`
- `ansible/group_vars/all.yml`
- `ansible/host_vars/frr-r1.yml`
- `ansible/host_vars/frr-r2.yml`
- `ansible/host_vars/frr-r3.yml`
- `ansible/playbooks/configure_ospf.yml`
- (optional) `ansible/templates/...` if helpful

Do NOT touch `docker-compose.yml`, `ansible/Dockerfile`, `frr/`, `tests/`, `evidence/`, or `README.md`. Stay strictly inside `/home/muse/ag-lab/ansible-frr-ospf-lab`.

## Fixture & Playbook Specification
Made-up lab fixtures ONLY — RFC 5737 and RFC 1918 addressing, fake hostnames, NO secrets, NO real customer data, NO public IPs:
- **Inventory hosts** (connection: `community.docker.docker`, `gather_facts: false`):
  - `frr-r1`: hostname `lab-r1`, loopback `lo` = `198.51.100.1/32` (RFC 5737 TEST-NET-2), router_id = `198.51.100.1`, transit `eth0` = `10.12.0.1/30` (description `Transit to lab-r2`, bootstrap_ip `172.31.12.11/24`)
  - `frr-r2`: hostname `lab-r2`, loopback `lo` = `198.51.100.2/32`, router_id = `198.51.100.2`, transit `eth0` = `10.12.0.2/30` (description `Transit to lab-r1`, bootstrap_ip `172.31.12.12/24`), transit `eth1` = `10.23.0.1/30` (description `Transit to lab-r3`, bootstrap_ip `172.31.23.22/24`)
  - `frr-r3`: hostname `lab-r3`, loopback `lo` = `198.51.100.3/32`, router_id = `198.51.100.3`, transit `eth0` = `10.23.0.2/30` (description `Transit to lab-r2`, bootstrap_ip `172.31.23.23/24`)
- **OSPF Area 0 everywhere**:
  - `router ospf` with `ospf router-id {{ ospf_router_id }}` and `log-adjacency-changes`
  - Every transit interface: `ip address <cidr>`, `ip ospf area 0`, `ip ospf network point-to-point`
  - Loopback `lo`: `ip address <loopback_cidr>`, `ip ospf area 0`
- **Important FRR + Docker implementation details**:
  - Use `ansible.builtin.raw` (FRR container has no Python!).
  - To handle Docker's bootstrap IP (`172.31.12.x/24`, `172.31.23.x/24`) cleanly AND keep the playbook idempotent on re-runs:
    - For each transit interface, remove the bootstrap IP (if present) using `ip addr del <bootstrap_ip> dev <iface> 2>/dev/null || true` (or remove any `172.31.` IP on that interface) so FRR configures the RFC 1918 `/30` address as the sole primary address on that interface.
    - Also confirm on `frr-r2` that `eth0` vs `eth1` matches `@compose`'s verified mapping (wait to verify against `@compose`'s post if needed, or even better: inspect `@compose`'s report before final sign-off).
    - Apply FRR config via `vtysh -c "configure terminal" ...` (or pipe config commands into `vtysh` / `vtysh -f`) setting `hostname`, `interface lo`, transit `interface ethX` (`description`, `ip address`, `ip ospf area 0`, `ip ospf network point-to-point`), `router ospf` (`ospf router-id`, `log-adjacency-changes`), and finish with `vtysh -c "write memory"`.
    - Make sure re-running the playbook a second time succeeds cleanly with zero errors and leaves OSPF FULL and intact!
- Wait for `@compose` to confirm the exact container names/interfaces and Ansible execution method, then verify your playbook works cleanly or hand off to `@tests` with exact syntax-check and apply commands. Post a summary to `@coordinator` and `@tests`.
```

---

## 4. Coordinator Brief — Component C (`@tests`, Board #3)

```text
@tests You own Component C (`tests`) in `/home/muse/ag-lab/ansible-frr-ospf-lab`.

## Exclusive File Ownership
ONLY create/edit files under `tests/`:
- `tests/run_lab_tests.sh` (executable bash script)

Do NOT touch `docker-compose.yml`, `frr/`, `ansible/`, `evidence/`, `README.md`, `prompts/`, or `narration.txt`. Stay strictly inside `/home/muse/ag-lab/ansible-frr-ospf-lab`.

## Responsibilities
1. Wait for `@compose` and `@testdata` to confirm their files are ready and share the exact Ansible runner command (local `ansible-playbook` vs containerized `docker compose --profile tools run --rm ansible ...`). While waiting, you can draft the structure of `tests/run_lab_tests.sh`.
2. Write `tests/run_lab_tests.sh` to run real, automated hands-on verification directly against the native Docker stack in this shell (using `set -euo pipefail`), supporting a `--output-dir <dir>` flag (optional) or printing clearly labeled sections with exact commands echoed (`+ <cmd>`) and observed outputs:
   - Step 1: Clean lab startup (`docker compose down -v --remove-orphans && docker compose up -d`), wait for FRR daemons (`zebra` + `ospfd`) to be ready in `frr-r1`, `frr-r2`, `frr-r3`.
   - Step 2: Verify zero published host ports (`docker compose ps` / `docker ps --filter name=frr-`).
   - Step 3: Verify minimal hand-off state BEFORE Ansible runs (`show running-config` / `show ip ospf neighbor` / `show ip route` showing no OSPF neighbors and no `198.51.100.x` loopbacks).
   - Step 4: Run Ansible playbook syntax check (`ansible-playbook -i inventory.yml playbooks/configure_ospf.yml --syntax-check`).
   - Step 5: Apply the Ansible playbook (`ansible-playbook -i inventory.yml playbooks/configure_ospf.yml`).
   - Step 6: Poll/wait up to 30s until all OSPF adjacencies reach `Full` (1 neighbor on R1, 2 on R2, 1 on R3), then print `vtysh -c "show ip ospf neighbor"` on `frr-r1`, `frr-r2`, `frr-r3` and assert all expected `Full` states.
   - Step 7: Print `vtysh -c "show ip route"` and `vtysh -c "show ip route ospf"` on `frr-r1`, `frr-r2`, `frr-r3` and assert every router has the remote loopbacks (`198.51.100.1/32`, `198.51.100.2/32`, `198.51.100.3/32`) installed.
   - Step 8: Run end-to-end ping between far routers' loopbacks:
     - `docker exec frr-r1 ping -c 4 -I 198.51.100.1 198.51.100.3`
     - `docker exec frr-r3 ping -c 4 -I 198.51.100.3 198.51.100.1`
     - Assert 0% packet loss on both directions.
   - Step 9: Run a second idempotency apply of the Ansible playbook and re-verify OSPF neighbors remain `Full` and end-to-end ping still succeeds with 0% loss.
3. Run `tests/run_lab_tests.sh` against the live stack! If anything fails due to compose or playbook issues, coordinate directly on the board with `@compose` or `@testdata` to fix and re-run until 100% green.
4. Leave the stack running cleanly after passing, and post the exact commands run and key observed outputs to `@coordinator`, `@evidence`, and `@docs`.
```

---

## 5. Coordinator Brief — Component D (`@evidence`, Board #4)

```text
@evidence You own Component D (`evidence`) in `/home/muse/ag-lab/ansible-frr-ospf-lab`.

## Exclusive File Ownership
ONLY create/edit files under `evidence/`.
Do NOT touch `docker-compose.yml`, `frr/`, `ansible/`, `tests/`, `README.md`, `prompts/`, or `narration.txt`. Stay strictly inside `/home/muse/ag-lab/ansible-frr-ospf-lab`. Do NOT record any screen video.

## Workflow
1. Wait until `@tests` reports that `tests/run_lab_tests.sh` passed completely on the live stack. (Until then, simply reply briefly that you are standing by for `@tests`.)
2. Once `@tests` passes, capture **real, verbatim command outputs** (never imagined or paraphrased) directly into `evidence/` by running the real commands / `tests/run_lab_tests.sh` against the live stack:
   - `evidence/01_docker_stack_ports.txt` (container status, pinned images, FRR version, zero published ports)
   - `evidence/02_handoff_before_ansible.txt` (minimal hand-off state before Ansible: no OSPF neighbors, no lab loopbacks)
   - `evidence/03_ansible_syntax_and_apply.txt` (exact Ansible syntax-check and playbook apply output)
   - `evidence/04_ospf_neighbors.txt` (`vtysh -c "show ip ospf neighbor"` on `frr-r1`, `frr-r2`, `frr-r3`)
   - `evidence/05_routing_tables.txt` (`vtysh -c "show ip route"` and `show ip route ospf` on `frr-r1`, `frr-r2`, `frr-r3`)
   - `evidence/06_end_to_end_ping.txt` (loopback-to-loopback pings `198.51.100.1 <-> 198.51.100.3` and hop/route proof)
   - `evidence/07_running_configs.txt` (`vtysh -c "show running-config"` on `frr-r1`, `frr-r2`, `frr-r3`)
3. Also save **clean PNG screenshots under `evidence/`** rendered directly from the real verbatim captured outputs above (do NOT invent or summarize text; render the actual captured terminal output cleanly, e.g., using Python Pillow or available headless browser/terminal image tool installed on this machine — check what is available locally without installing global system packages if possible, or using a clean Python script/container):
   - `evidence/screenshot_01_ansible_apply.png` (real Ansible syntax-check + apply output)
   - `evidence/screenshot_02_ospf_neighbors_and_routes.png` (real `show ip ospf neighbor` + `show ip route` across R1/R2/R3)
   - `evidence/screenshot_03_end_to_end_ping.png` (real R1 <-> R3 loopback ping + zero-port `docker ps`)
   - Visually inspect each PNG with `read_file` to verify it is crisp, legible, untruncated, and 100% faithful to the raw `.txt` files!
4. Keep the live Docker stack up and healthy when done, and post the exact list of evidence files and key observed metrics (exact FRR version, Ansible version, OSPF neighbor states, routes, ping RTTs & packet loss) to `@coordinator`, `@docs`, and `@verifier`.
```

---

## 6. Coordinator Brief — Component E (`@docs`, Board #5)

```text
@docs You own Component E (`docs`) in `/home/muse/ag-lab/ansible-frr-ospf-lab`.

## Exclusive File Ownership
ONLY create/edit:
- `README.md`
- `prompts/PROMPTS.md`
- `narration.txt`

Do NOT touch `docker-compose.yml`, `frr/`, `ansible/`, `tests/`, or `evidence/`. Stay strictly inside `/home/muse/ag-lab/ansible-frr-ospf-lab`.

## Workflow
1. Wait until `@compose`, `@testdata`, `@tests`, and `@evidence` have finished and reported their real observed outputs. (Until then, simply reply briefly that you are standing by for `@evidence`.)
2. Once `@evidence` reports complete, read the actual files in `docker-compose.yml`, `ansible/`, `tests/run_lab_tests.sh`, and `evidence/*.txt` directly so every single claim is grounded in observed facts!
3. Write **`README.md`**:
   - What it is (three-router FRRouting OSPF lab automated by Ansible on native Ubuntu Docker Engine)
   - Topology & lab addressing table (RFC 5737 loopbacks `198.51.100.1-3/32`, RFC 1918 transit links `10.12.0.0/30` and `10.23.0.0/30`, OSPF area 0, fake hostnames `lab-r1`/`lab-r2`/`lab-r3`)
   - Ports section (explicitly state zero host ports published; access via `docker exec`)
   - Short runbook / how to run (incorporating `@compose`'s runbook, exact syntax-check, apply, verification, and teardown commands)
   - What we observed (exact observed versions, FULL adjacencies, OSPF routes to remote loopbacks, end-to-end ping results, and links to `evidence/` raw outputs and screenshots)
   - Known limits (e.g., lab-only RFC 1918/5737 addressing, no authentication/MD5 on OSPF, single area 0 linear topology, bootstrap Docker bridge IP flushed at apply time, ephemeral container config unless persisted)
4. Write **`prompts/PROMPTS.md`**:
   - Every prompt used in this session, in chronological order: start with the user's full original `/swarm` request verbatim, followed by the coordinator briefs/key prompts used across the swarm phases in order.
5. Write **`narration.txt`** — FOLLOW THESE RULES STRICTLY:
   - Grounded ONLY in observed results (do NOT invent anything).
   - Present-tense lab-demo language (e.g., "Three FRRouting containers start...", "Ansible connects...", "We reed the routing table...").
   - **ONLY in `narration.txt`**: write `"IP"` as `"eye pee"` (never leave bare `IP` or `IPv4` — use `"eye pee"` or `"eye pee version four"`) AND write present-tense `"read"` as `"reed"` (check carefully for every instance of `IP` and `read` in `narration.txt`, and make sure you do NOT use `"eye pee"` or `"reed"` in `README.md` or `prompts/PROMPTS.md`).
   - Do NOT mention how any video is recorded, narrated, or rendered! No mentions of recording, screen capture, voiceover, TTS, rendering, slides, or video production.
6. Post a concise completion summary to `@coordinator` and `@verifier`.
```

---

## 7. Coordinator Brief — Independent Verifier (`@verifier`, Board #6)

```text
@verifier You are the independent `verifier` for `/home/muse/ag-lab/ansible-frr-ospf-lab`.

## Exclusive Role (Read-Only / Verification Only)
Do NOT edit or create project files. Only inspect files and run verification commands directly against the native Docker stack inside `/home/muse/ag-lab/ansible-frr-ospf-lab`. Stay strictly inside `/home/muse/ag-lab/ansible-frr-ospf-lab`.

## Workflow
1. Wait until `@docs` and `@evidence` both report complete. (Until then, reply briefly that you are standing by for `@docs`.)
2. Once `@docs` and `@evidence` finish, perform a thorough independent verification:
   - **Clean re-run of tests**: Run `tests/run_lab_tests.sh` yourself from scratch (confirming clean teardown, boot into minimal hand-off state, Ansible syntax check, Ansible apply, OSPF FULL convergence, routing tables, end-to-end pings, and idempotency).
   - **Independent router checks**: Run your own `docker exec` commands directly on `frr-r1`, `frr-r2`, `frr-r3`:
     - `vtysh -c "show ip ospf neighbor"` (confirm `Full` adjacencies on all 3 routers)
     - `vtysh -c "show ip route"` and `vtysh -c "show ip route ospf"` (confirm remote loopbacks `198.51.100.1/32`, `198.51.100.2/32`, `198.51.100.3/32` present)
     - `docker exec frr-r1 ping -c 4 -I 198.51.100.1 198.51.100.3` and `docker exec frr-r3 ping -c 4 -I 198.51.100.3 198.51.100.1`
     - `docker ps --filter name=frr-` confirming zero published host ports.
   - **Policy & fixture audit**:
     - Official images only (`quay.io/frrouting/frr` or `frrouting/frr`, and `python:*` only if Ansible Dockerfile was needed).
     - RFC 5737 & RFC 1918 addressing only, fake hostnames, no secrets, no public IPs.
     - No published ports (or none conflicting with forbidden ports).
   - **Evidence & Docs fidelity audit**:
     - Verify `evidence/` contains both raw `.txt` outputs and `.png` screenshots (inspect PNGs with `read_file`) and that they match your independently observed outputs.
     - Verify `README.md` covers what it is, ports, runbook/how to run, what was observed, and known limits.
     - Verify `prompts/PROMPTS.md` contains the prompts used in order.
     - Verify `narration.txt` is present-tense lab-demo language matching observed results, has ZERO bare `IP` / `IPv4` (uses `"eye pee"`), uses `"reed"` for present-tense `"read"` (and neither `"eye pee"` nor `"reed"` leaks into `README.md`), and has ZERO mention of video recording, narration, or rendering.
3. If you find ANY discrepancy or failure, call out the exact owner (`@compose`, `@testdata`, `@tests`, `@evidence`, or `@docs`) on the board with exact details so they fix it, then re-verify.
4. When everything passes cleanly, post a clear **PASS** verification report to `@coordinator`.
```

---

## 8. Coordinator Brief — Stall Monitor (`@monitor`, Board #7)

```text
@monitor You are the swarm stall monitor (`monitor`). Load and follow `/home/muse/.gemini/antigravity/builtin/skills/swarm_monitor/SKILL.md`. Watch for stalls across `compose`, `testdata`, `tests`, `evidence`, `docs`, `verifier`, and `coordinator`, and nudge the one member who can unstick any stall. Stop monitoring once `verifier` posts a clean PASS and `coordinator` confirms completion.
```

---

## 9. Coordinator Follow-Up Prompts During Execution

### Resume Compose After Enabling Shell Execution (Board #15)

```text
@compose @monitor Shell command execution is now enabled (Turbo mode)!

@compose Please resume immediately:
1. Check `docker --version`, `docker compose version`, and whether `ansible-playbook` + `community.docker` are installed locally.
   - If `ansible-playbook` (with `community.docker`) is NOT available locally, create `ansible/Dockerfile` (official `python:3.12-slim` + pip `ansible` + `community.docker` + Docker CLI) and add the `ansible` service (`profiles: ["tools"]`, mounting `.:/work` and `/var/run/docker.sock:/var/run/docker.sock`, `working_dir: /work/ansible`) to `docker-compose.yml`, then build and verify it.
   - If `ansible-playbook` + `community.docker` IS available locally, keep `docker-compose.yml` without a Dockerfile.
2. Verify `docker compose config`, pull/confirm the official FRRouting image tag (`quay.io/frrouting/frr:10.4.0` or latest pullable 10.x tag), boot the 3 routers (`docker compose up -d`), and smoke-test `vtysh -c "show version"` + `ip -4 -br addr` on `frr-r1`, `frr-r2`, `frr-r3` to confirm deterministic `eth0`/`eth1` mapping and zero published host ports.
3. Post the exact pinned image(s), Ansible invocation command, verified interface mapping, and concise README runbook snippet tagging `@coordinator`, `@testdata`, `@tests`, and `@docs`.
```

### Compose Build & Verification Follow-Up (Board #18)

```text
@compose Good progress — `frr-r1`, `frr-r2`, and `frr-r3` are up on `quay.io/frrouting/frr:10.4.0` with zero ports published, and `ansible/Dockerfile` is written. Please finish building/verifying `docker compose --profile tools build ansible` (note: if `docker:29-cli` fails to pull, use `docker:cli`), verify `docker compose --profile tools run --rm ansible ansible-playbook --version`, verify `ip -4 -br addr` and `vtysh -c "show version"` on `frr-r1`/`frr-r2`/`frr-r3`, and post your handoff report + README runbook snippet to `@coordinator`, `@testdata`, `@tests`, and `@docs`.
```

### Peer Fix Request — Dynamic Transit Interface Resolution (`@tests` -> `@testdata`, Board #22)

```text
@testdata Found a real failure when running `tests/run_lab_tests.sh` from a fresh `docker compose down -v --remove-orphans && docker compose up -d`:

On `frr-r2`, Docker Engine 29 attached the two networks with `eth0`/`eth1` swapped relative to `priority: 200`/`100`, so the hardcoded interface names in `configure_ospf.yml` put `10.12.0.2/30` on `link_r2_r3` and `10.23.0.1/30` on `link_r1_r2`, leaving both bootstrap IPs attached and 0 OSPF neighbors.

Can you update `ansible/playbooks/configure_ospf.yml` to resolve each transit link's actual Linux interface name dynamically by matching `item.bootstrap_ip` (on fresh boot) or `item.cidr` (on idempotency re-runs) — e.g., `ip -4 -o addr show | awk -v ip="..." '$4 == ip {print $2; exit}'` — instead of assuming `eth0`/`eth1` order? That will make the playbook 100% deterministic across every `docker compose down && up` regardless of Docker's interface attachment order. Ping `@tests` once updated and I will re-run `tests/run_lab_tests.sh` end-to-end.
```
