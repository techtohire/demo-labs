# Ansible + FRRouting Three-Router OSPF Lab

A local NetOps lab running three [FRRouting (FRR)](https://frrouting.org/) containers on Ubuntu Linux with native Docker Engine, configured end-to-end by Ansible over Docker (`community.docker.docker`) with **zero published host ports**.

Routers boot into a minimal hand-off state (no `frr.conf`, no lab addresses, and no OSPF configuration). An Ansible playbook configures hostnames, RFC 5737 loopbacks, RFC 1918 point-to-point transit links, and single-area OSPF Area 0 across all three routers, then persists each router's running configuration with `write memory`.

---

## Topology & Lab Addressing

All addressing uses RFC 5737 documentation space (`198.51.100.0/24`, TEST-NET-2) and RFC 1918 private space (`10.12.0.0/30`, `10.23.0.0/30`, and Docker bridge bootstrap subnets `172.31.12.0/24`, `172.31.23.0/24`) with synthetic lab hostnames (`lab-r1`, `lab-r2`, `lab-r3`). No secrets, customer data, or public IP addresses are used.

```text
+-------------------+         link_r1_r2         +-------------------+         link_r2_r3         +-------------------+
|  lab-r1 (frr-r1)  |  10.12.0.1/30  10.12.0.2/30|  lab-r2 (frr-r2)  |  10.23.0.1/30  10.23.0.2/30|  lab-r3 (frr-r3)  |
| lo: 198.51.100.1  +----------------------------+ lo: 198.51.100.2  +----------------------------+ lo: 198.51.100.3  |
|   OSPF Area 0     |       point-to-point       |   OSPF Area 0     |       point-to-point       |   OSPF Area 0     |
+-------------------+                            +-------------------+                            +-------------------+
```

| Container | FRR Hostname | OSPF Router ID | Loopback (`lo`) | Transit Links (OSPF Area 0, `point-to-point`) | Docker Bootstrap IP (removed at apply) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `frr-r1` | `lab-r1` | `198.51.100.1` | `198.51.100.1/32` | `link_r1_r2`: `10.12.0.1/30` (`Transit to lab-r2`) | `172.31.12.11/24` |
| `frr-r2` | `lab-r2` | `198.51.100.2` | `198.51.100.2/32` | `link_r1_r2`: `10.12.0.2/30` (`Transit to lab-r1`)<br>`link_r2_r3`: `10.23.0.1/30` (`Transit to lab-r3`) | `172.31.12.12/24`<br>`172.31.23.22/24` |
| `frr-r3` | `lab-r3` | `198.51.100.3` | `198.51.100.3/32` | `link_r2_r3`: `10.23.0.2/30` (`Transit to lab-r2`) | `172.31.23.23/24` |

> **Note on Linux interface naming:** `ansible/playbooks/configure_ospf.yml` resolves each transit link's actual Linux interface name (`eth0` / `eth1`) dynamically by matching the link's Docker bootstrap IP (or configured `/30` CIDR on re-runs), so `frr-r2` always maps `10.12.0.2/30` to `link_r1_r2` and `10.23.0.1/30` to `link_r2_r3` even when Docker attaches the two networks in varying order.

---

## Ports & Network Isolation

- **Published host ports:** **None (`0`)**. Neither the three FRR routers nor the Ansible runner publish or bind any TCP/UDP ports on the host (`PORTS` is empty in `docker ps` and `Ports={}` in `docker inspect`).
- **Router-to-router networks:** `link_r1_r2` (`172.31.12.0/24`) and `link_r2_r3` (`172.31.23.0/24`) are Docker `bridge` networks with `internal: true`.
- **Management & automation access:** All CLI inspection uses `docker exec <container> vtysh ...`. Because `ansible-playbook` is not installed on the host, the `ansible` service (`profiles: ["tools"]`, `network_mode: none`) builds from official `python:3.12-slim` + `docker:29-cli` and connects to `frr-r1`, `frr-r2`, and `frr-r3` via `/var/run/docker.sock` using `community.docker.docker`.

---

## Repository Layout

- `docker-compose.yml` — Three FRR 10.4.0 routers, two internal bridge networks, and the `tools`-profile Ansible runner
- `frr/daemons`, `frr/vtysh.conf` — Minimal FRR daemon config (`zebra=yes`, `ospfd=yes`, `vtysh_enable=yes`) mounted read-only; `frr.conf` is intentionally unmounted so routers boot blank and `write memory` works
- `ansible/Dockerfile` — Containerized Ansible runner (`python:3.12-slim` + `docker:29-cli`, `ansible-core`, `community.docker`)
- `ansible/ansible.cfg`, `ansible/inventory.yml`, `ansible/group_vars/all.yml`, `ansible/host_vars/frr-r*.yml`, `ansible/playbooks/configure_ospf.yml` — Inventory, lab fixtures, and idempotent OSPF playbook
- `tests/run_lab_tests.sh` — Full automated 9-step end-to-end verification script
- `evidence/` — Verbatim command outputs (`.txt`) and terminal screenshots (`.png`) from a clean live run
- `prompts/PROMPTS.md` — Chronological record of all prompts used in this session
- `narration.txt` — Present-tense lab-demo script grounded in observed outputs

---

## Runbook / How to Run

Run all commands from `/home/muse/ag-lab/ansible-frr-ospf-lab`:

```bash
# 1. Start the three FRRouting routers in minimal hand-off state (zero host ports)
docker compose up -d

# 2. Build the containerized Ansible runner (only needed once)
docker compose --profile tools build ansible

# 3. Syntax-check the OSPF playbook
docker compose --profile tools run --rm -T ansible \
  ansible-playbook -i inventory.yml playbooks/configure_ospf.yml --syntax-check

# 4. Apply the OSPF playbook (re-run anytime to verify idempotency)
docker compose --profile tools run --rm -T ansible \
  ansible-playbook -i inventory.yml playbooks/configure_ospf.yml

# 5. Inspect OSPF neighbors, routes, and end-to-end loopback reachability via docker exec
docker exec frr-r1 vtysh -c "show ip ospf neighbor"
docker exec frr-r2 vtysh -c "show ip ospf neighbor"
docker exec frr-r3 vtysh -c "show ip ospf neighbor"

docker exec frr-r1 vtysh -c "show ip route ospf"
docker exec frr-r2 vtysh -c "show ip route ospf"
docker exec frr-r3 vtysh -c "show ip route ospf"

docker exec frr-r1 ping -c 4 -I 198.51.100.1 198.51.100.3
docker exec frr-r3 ping -c 4 -I 198.51.100.3 198.51.100.1

# 6. Tear down the lab cleanly
docker compose down -v --remove-orphans
```

### Automated End-to-End Test Suite

To tear down, boot from a clean minimal state, syntax-check, apply, assert `Full` adjacencies, verify OSPF loopback routes, ping end-to-end, and confirm idempotency (`changed=0` on a second run):

```bash
./tests/run_lab_tests.sh
```

Use `./tests/run_lab_tests.sh --output-dir <dir>` to also tee the full test transcript to `<dir>/run_lab_tests.log`.

---

## What We Observed

All metrics below were captured verbatim from a clean live run on this host (see `evidence/`).

### Observed Tooling & Container Versions

- **Host Docker Engine:** `Docker version 29.10.1, build c48360f`
- **Docker Compose:** `Docker Compose version v5.8.1`
- **FRRouting image:** `quay.io/frrouting/frr:10.4.0` (`FRRouting 10.4_git (3b3a01f6a922) on Linux(7.0.0-44-generic)`)
- **Active FRR daemons on all 3 routers:** `mgmtd zebra ospfd watchfrr staticd`
- **Ansible runner (`ansible/Dockerfile`):** `python:3.12-slim` (`Python 3.12.16`) + `docker:29-cli`, `ansible-playbook [core 2.21.6]`, `community.docker 5.4.1`, `Jinja 3.1.6`, `PyYAML 6.0.4`
- **Published host ports:** `Ports={}` on `/frr-r1`, `/frr-r2`, and `/frr-r3`

### Minimal Hand-Off State (Before Ansible)

- Each router booted with its default container-ID hostname (`3b3a01f6a922`, `acc7d44abc1e`, `1c8a1c5b70c8`) and only `service integrated-vtysh-config` in running configuration.
- `show ip ospf neighbor` returned `% OSPF is not enabled in vrf default` on all three routers.
- `show ip route` contained only the Docker bridge bootstrap subnets (`172.31.12.0/24` and/or `172.31.23.0/24`) and no `198.51.100.x` routes.

### Ansible Syntax Check, Apply, and Idempotency

- `--syntax-check` exited `0`: `playbook: playbooks/configure_ospf.yml`.
- **Run 1 (initial apply):** `ok=7 changed=3 unreachable=0 failed=0` on `frr-r1`, `frr-r2`, and `frr-r3` (set hostnames, flushed Docker bootstrap `172.31.x.y/24` addresses, applied loopback/transit/OSPF Area 0 config, and saved with `write memory`).
- **Run 2 (idempotency re-run):** `ok=7 changed=0 unreachable=0 failed=0` on `frr-r1`, `frr-r2`, and `frr-r3` with zero adjacency flaps.

### OSPF Adjacencies (`show ip ospf neighbor`)

| Router | Neighbor ID | State | Neighbor Address | Local Interface |
| :--- | :--- | :--- | :--- | :--- |
| `frr-r1` (`lab-r1`) | `198.51.100.2` | `Full/-` | `10.12.0.2` | `eth0:10.12.0.1` |
| `frr-r2` (`lab-r2`) | `198.51.100.1` | `Full/-` | `10.12.0.1` | `eth0:10.12.0.2` |
| `frr-r2` (`lab-r2`) | `198.51.100.3` | `Full/-` | `10.23.0.2` | `eth1:10.23.0.1` |
| `frr-r3` (`lab-r3`) | `198.51.100.2` | `Full/-` | `10.23.0.1` | `eth0:10.23.0.2` |

### OSPF Routes Installed in FIB (`show ip route ospf`)

- **`frr-r1` (`lab-r1`):** `O>* 198.51.100.2/32 [110/10]`, `O>* 198.51.100.3/32 [110/20]`, and `O>* 10.23.0.0/30 [110/20]` via `10.12.0.2` (`eth0`)
- **`frr-r2` (`lab-r2`):** `O>* 198.51.100.1/32 [110/10]` via `10.12.0.1` (`eth0`), `O>* 198.51.100.3/32 [110/10]` via `10.23.0.2` (`eth1`)
- **`frr-r3` (`lab-r3`):** `O>* 198.51.100.1/32 [110/20]`, `O>* 198.51.100.2/32 [110/10]`, and `O>* 10.12.0.0/30 [110/20]` via `10.23.0.1` (`eth0`)

### End-to-End Loopback Reachability (R1 <-> R3)

- **`frr-r1` (`198.51.100.1`) -> `frr-r3` (`198.51.100.3`):**
  - `traceroute`: 2 hops — hop 1 `10.12.0.2` (`0.011 ms`), hop 2 `198.51.100.3` (`0.006 ms`)
  - `ping -c 4 -I 198.51.100.1 198.51.100.3`: `4 packets transmitted, 4 packets received, 0% packet loss`, `ttl=63`, `round-trip min/avg/max = 0.083/0.116/0.152 ms`
- **`frr-r3` (`198.51.100.3`) -> `frr-r1` (`198.51.100.1`):**
  - `traceroute`: 2 hops — hop 1 `10.23.0.1` (`0.017 ms`), hop 2 `198.51.100.1` (`0.013 ms`)
  - `ping -c 4 -I 198.51.100.3 198.51.100.1`: `4 packets transmitted, 4 packets received, 0% packet loss`, `ttl=63`, `round-trip min/avg/max = 0.122/0.155/0.239 ms`

### Evidence Artifacts

**Raw verbatim command outputs:**
- [evidence/01_docker_stack_ports.txt](evidence/01_docker_stack_ports.txt) — Docker/Compose/FRR/Ansible versions, active daemons, and zero published ports
- [evidence/02_handoff_before_ansible.txt](evidence/02_handoff_before_ansible.txt) — Pre-Ansible minimal hand-off state across all 3 routers
- [evidence/03_ansible_syntax_and_apply.txt](evidence/03_ansible_syntax_and_apply.txt) — `--syntax-check`, initial apply (`changed=3`), and idempotency re-run (`changed=0`)
- [evidence/04_ospf_neighbors.txt](evidence/04_ospf_neighbors.txt) — `show ip ospf neighbor` across `frr-r1`, `frr-r2`, and `frr-r3`
- [evidence/05_routing_tables.txt](evidence/05_routing_tables.txt) — `show ip route` and `show ip route ospf` across all 3 routers
- [evidence/06_end_to_end_ping.txt](evidence/06_end_to_end_ping.txt) — Route lookups, 2-hop `traceroute`, and bidirectional loopback pings (`198.51.100.1 <-> 198.51.100.3`)
- [evidence/07_running_configs.txt](evidence/07_running_configs.txt) — Post-Ansible `show running-config` on all 3 routers

**Terminal screenshots rendered verbatim from the raw outputs:**
- [evidence/screenshot_01_ansible_apply.png](evidence/screenshot_01_ansible_apply.png) — Ansible syntax check, initial apply, and idempotency re-run
- [evidence/screenshot_02_ospf_neighbors_and_routes.png](evidence/screenshot_02_ospf_neighbors_and_routes.png) — OSPF `Full/-` neighbors and routing tables across R1, R2, and R3
- [evidence/screenshot_03_end_to_end_ping.png](evidence/screenshot_03_end_to_end_ping.png) — Zero-port container check, route lookups, 2-hop traceroutes, and end-to-end loopback pings

---

## Known Limits

- **Lab-only addressing and hostnames:** Uses RFC 5737 (`198.51.100.0/24`) and RFC 1918 (`10.12.0.0/30`, `10.23.0.0/30`) ranges with fake hostnames (`lab-r1`–`lab-r3`); intended strictly for local lab automation, not production deployment.
- **No OSPF security or fast-failover features:** OSPF runs in clear text (no MD5/SHA authentication), without BFD, passive-interface policies, or prefix filtering.
- **Single-area linear topology:** Uses a single OSPF Area 0 across three routers in a chain (`R1—R2—R3`), with no multi-area ABR/ASBR hierarchy or redundant ECMP paths.
- **Bootstrap IP flushing at apply time:** Docker assigns `172.31.12.x/24` and `172.31.23.x/24` bootstrap addresses when attaching containers to the internal bridge networks; the playbook flushes these IPv4 addresses from the transit interfaces so FRR owns the `/30` point-to-point addressing cleanly.
- **Ephemeral router configuration:** `write memory` writes `/etc/frr/frr.conf` inside each container's writable layer, which resets to the minimal hand-off state whenever containers are recreated (`docker compose down -v`).
- **Docker socket access for Ansible:** The containerized `ansible` tools runner mounts `/var/run/docker.sock` to execute commands via `community.docker.docker` without requiring SSH daemons or published host ports.
