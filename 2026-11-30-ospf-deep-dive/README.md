# OSPF Deep Dive — FRRouting Docker Lab

A self-contained, vendor-neutral OSPFv2 lab built on **FRRouting (`quay.io/frrouting/frr:10.4.0`)** that makes OSPF's link-state machinery directly observable through `vtysh`: neighbor states, DR/BDR election (including non-preemption), LSA Types 1 through 5, interface cost and SPF recalculation (including ECMP), and stub area filtering.

- **Safe by default:** Zero published host ports, isolated `internal: true` Docker bridges, RFC 1918 and RFC 5737 (`198.51.100.0/24`) addressing only, and no credentials or authentication secrets.
- **Access:** All interaction is via `docker compose exec <router> vtysh`.

---

## Topology

```text
                Area 0.0.0.0 (Backbone)                     Area 0.0.0.1
  +-------------------------------------------------+    +----------------+
  |   Broadcast LAN: 10.0.0.0/24 (cost 10)          |    |  10.0.1.0/24   |
  |   +-------+   +-------+   +-------+   +-------+ |    |  (p2p, cost 10)|
  |   |  r1   |   |  r2   |   |  r3   |   |  r4   | |    |                |
  |   | ASBR  |   |  DR   |   |ABR/BDR|   |DROther| |    |   +-------+    |
  |   |Pri 10 |   |Pri 100|   |Pri 50 |   |Pri 10 |=========>|  r5   |    |
  |   |.0.11  |   |.0.12  |   |.0.13  |   |.0.14  | |    |   |.1.15  |    |
  |   +---+---+   +-------+   +---+---+   +-------+ |    |   +-------+    |
  |       |                       |                 |    +----------------+
  |       +----- 10.0.2.0/24 -----+                 |
  |        (p2p alt link, cost 50)                  |
  +-------------------------------------------------+
  External prefix redistributed on r1 (ASBR): 198.51.100.0/24 (E2, metric 20)
```

| Router | Role | Router ID (Loopback `/32`) | Area 0 LAN (`10.0.0.0/24`) | Alternate Link (`10.0.2.0/24`) | Area 1 (`10.0.1.0/24`) |
|---|---|---|---|---|---|
| `r1` | Area 0 ASBR, DROther | `10.255.0.1` | `10.0.0.11` (cost 10, pri 10) | `10.0.2.11` (p2p, cost 50) | — |
| `r2` | Area 0 DR | `10.255.0.2` | `10.0.0.12` (cost 10, pri 100) | — | — |
| `r3` | ABR (Area 0 / Area 1), BDR | `10.255.0.3` | `10.0.0.13` (cost 10, pri 50) | `10.0.2.13` (p2p, cost 50) | `10.0.1.13` (p2p, cost 10) |
| `r4` | Area 0 DROther | `10.255.0.4` | `10.0.0.14` (cost 10, pri 10) | — | — |
| `r5` | Area 1 Internal | `10.255.0.5` | — | — | `10.0.1.15` (p2p, cost 10) |

> **Interface determinism:** Multi-homed containers (`r1` and `r3`) run `configs/start-frr.sh` at boot to bind each `frr.conf` interface stanza to whichever Linux `eth*` interface holds `10.0.0.x`, `10.0.2.x`, and `10.0.1.x`.

---

## Quick Start

```bash
cd lab
docker compose up -d
```

Wait ~45 seconds for the RFC 2328 40-second OSPF Wait Timer on the broadcast LAN (`10.0.0.0/24`) to complete DR/BDR election.

---

## Exercises

### Exercise 1 — Neighbor States, DR/BDR Election, and `2-Way/DROther`

Check OSPF neighbors on `r1` (a DROther) and the broadcast interface details on `r2` (the DR):

```bash
docker compose exec r1 vtysh -c "show ip ospf neighbor"
docker compose exec r2 vtysh -c "show ip ospf interface eth0"
```

**Expected output on `r1`** (interface names on `r1` may be `eth0`/`eth1` depending on Docker attach order; match by IP):

```text
Neighbor ID     Pri State           Up Time         Dead Time Address         Interface
10.255.0.3        1 Full/-          1m26s             33.673s 10.0.2.13       eth0:10.0.2.11
10.255.0.2      100 Full/DR         53.162s           36.839s 10.0.0.12       eth1:10.0.0.11
10.255.0.3       50 Full/Backup     53.159s           33.673s 10.0.0.13       eth1:10.0.0.11
10.255.0.4       10 2-Way/DROther   1m20s             39.896s 10.0.0.14       eth1:10.0.0.11
```

**Evidence:**
- **DR:** `r2` (`10.255.0.2`, interface `10.0.0.12`, Priority 100) — `show ip ospf interface eth0` on `r2` reports `State DR, Priority 100`, `Designated Router (ID) 10.255.0.2 Interface Address 10.0.0.12/24`, and `Adjacent neighbor count is 3`.
- **BDR:** `r3` (`10.255.0.3`, interface `10.0.0.13`, Priority 50) — shown as `Full/Backup` on `r1` and `Backup Designated Router (ID) 10.255.0.3` on `r2`.
- **DROther-to-DROther:** `r1` and `r4` (`10.255.0.4`) intentionally stop at `2-Way/DROther` per RFC 2328 Section 10.4.

---

### Exercise 2 — Link-State Database Tour (LSA Types 1, 2, 3, 4, and 5)

Dump the LSDB on `r3` (the ABR, which holds both Area 0 and Area 1 databases) and on `r5` (Area 1 internal):

```bash
docker compose exec r3 vtysh -c "show ip ospf database"
docker compose exec r5 vtysh -c "show ip ospf database"
docker compose exec r3 vtysh -c "show ip ospf database network"
docker compose exec r5 vtysh -c "show ip ospf database external"
```

**Expected LSAs and originators:**

| LSA Type | Section in `show ip ospf database` | Example Link ID | ADV Router (Originator) | Scope |
|---|---|---|---|---|
| **Type 1** (Router-LSA) | `Router Link States (Area 0.0.0.0)` | `10.255.0.1` | `10.255.0.1` (`r1`) | Area 0 only |
| **Type 2** (Network-LSA) | `Net Link States (Area 0.0.0.0)` | `10.0.0.12` | `10.255.0.2` (`r2`, the DR) | Area 0 only |
| **Type 3** (Summary-LSA) | `Summary Link States (Area 0.0.0.1)` | `10.0.0.0` (`10.0.0.0/24`) | `10.255.0.3` (`r3`, the ABR) | Area 1 only (re-originated by ABR) |
| **Type 4** (ASBR-Summary-LSA) | `ASBR-Summary Link States (Area 0.0.0.1)` | `10.255.0.1` | `10.255.0.3` (`r3`, the ABR) | Area 1 only (locates ASBR `r1`) |
| **Type 5** (AS-External-LSA) | `AS External Link States` | `198.51.100.0` (`198.51.100.0/24`, E2 metric 20) | `10.255.0.1` (`r1`, the ASBR) | AS-wide (Areas 0 and 1) |

Notice that `show ip ospf database network` on `r3` shows all four attached routers (`10.255.0.1` through `10.255.0.4`) listed by the DR `10.255.0.2` in Area 0, and **no** Type 2 Network-LSA exists in Area 1 because `10.0.1.0/24` is point-to-point.

---

### Exercise 3 — Interface Cost Change, ECMP, and SPF Recalculation

Inspect the baseline route to `r1`'s loopback (`10.255.0.1/32`) on `r3` and `r5`:

```bash
docker compose exec r3 vtysh -c "show ip route 10.255.0.1/32"
docker compose exec r5 vtysh -c "show ip route 10.255.0.1/32"
```

Baseline:
- `r3` reaches `10.255.0.1/32` via `10.0.0.11` (the broadcast LAN, metric **10**), ignoring the alternate link (cost 50).
- `r5` reaches `10.255.0.1/32` via `10.0.1.13` at metric **20** (Area 1 link cost 10 + ABR summary cost 10).

Now identify `r3`'s alternate-link interface (`10.0.2.13` — `eth1` by default) and lower its cost first to **10** (ECMP tie), then to **5** (new best path):

```bash
ALT_IF=$(docker compose exec -T r3 sh -c "ip -4 -o addr show | awk '\$4 ~ /^10\\.0\\.2\\./ {print \$2; exit}'")

# Step 3a: Tie both paths at cost 10 -> Equal-Cost Multipath (ECMP)
docker compose exec r3 vtysh -c "configure terminal" -c "interface $ALT_IF" -c "ip ospf cost 10" -c "end"
sleep 4
docker compose exec r3 vtysh -c "show ip route 10.255.0.1/32"

# Step 3b: Lower alternate link cost to 5 -> SPF switches best path and updates Area 1 summary
docker compose exec r3 vtysh -c "configure terminal" -c "interface $ALT_IF" -c "ip ospf cost 5" -c "end"
sleep 4
docker compose exec r3 vtysh -c "show ip route 10.255.0.1/32"
docker compose exec r5 vtysh -c "show ip route 10.255.0.1/32"
```

**Expected output:**
- At cost **10**, `r3` installs **two** ECMP next-hops at `metric 10`: `* 10.0.0.11, via eth0` and `* 10.0.2.11, via eth1`.
- At cost **5**, `r3` switches to a single best path `* 10.0.2.11, via eth1` at `metric 5`, and `r5`'s inter-area route drops from `metric 20` to `metric 15` (10 + 5).

Restore the baseline cost before Exercise 4:

```bash
docker compose exec r3 vtysh -c "configure terminal" -c "interface $ALT_IF" -c "ip ospf cost 50" -c "end"
```

---

### Exercise 4 — Non-Preemptive DR/BDR Election and Failover

Raise `r4`'s broadcast priority from `10` to `200` — higher than both DR `r2` (100) and BDR `r3` (50):

```bash
docker compose exec r4 vtysh -c "configure terminal" -c "interface eth0" -c "ip ospf priority 200" -c "end"
sleep 15
docker compose exec r1 vtysh -c "show ip ospf neighbor"
```

**Expected output (non-preemption):** `10.255.0.4` now shows `Pri 200`, **yet remains `2-Way/DROther`**. `10.255.0.2` (Pri 100) stays `Full/DR` and `10.255.0.3` (Pri 50) stays `Full/Backup`.

Now stop `r2` to trigger failover after the 40-second Dead Interval:

```bash
docker compose stop r2
sleep 45
docker compose exec r1 vtysh -c "show ip ospf neighbor"
```

**Expected output (BDR promotion + new BDR election):**
- `10.255.0.3` (Pri 50, the sitting BDR) promotes to `Full/DR` — it beats `r4` even though `r4` has priority 200, because RFC 2328 Section 9.4 promotes the existing BDR.
- `10.255.0.4` (Pri 200) is elected `Full/Backup` (BDR).

Restart `r2` and restore `r4`'s priority to `10`:

```bash
docker compose start r2
sleep 5
docker compose exec r4 vtysh -c "configure terminal" -c "interface eth0" -c "ip ospf priority 10" -c "end"
sleep 12
docker compose exec r1 vtysh -c "show ip ospf neighbor"
```

**Expected output:** `r2` (Pri 100) rejoins as `2-Way/DROther` — again confirming non-preemption while `r3` remains DR and `r4` remains BDR.

---

### Exercise 5 — Convert Area 1 to a Stub Area

Configure `area 0.0.0.1 stub` on **both** Area 1 routers (`r3` and `r5` — all routers in a stub area must agree on the stub flag in Hello packets):

```bash
docker compose exec r3 vtysh -c "configure terminal" -c "router ospf" -c "area 0.0.0.1 stub" -c "end"
docker compose exec r5 vtysh -c "configure terminal" -c "router ospf" -c "area 0.0.0.1 stub" -c "end"
docker compose exec r5 vtysh -c "clear ip ospf process"
sleep 12
docker compose exec r5 vtysh -c "show ip ospf database"
docker compose exec r5 vtysh -c "show ip route ospf"
```

> **Note on `clear ip ospf process`:** Immediately after enabling `area 0.0.0.1 stub`, `r5` drops `198.51.100.0/24` from its routing table and installs `0.0.0.0/0`, while `r3` MaxAges the Type 4 LSA. Clearing `r5`'s OSPF process rebuilds `r5`'s LSDB cleanly so no stale pre-stub Type 5 entry lingers in `show ip ospf database`.

**Expected output on `r5`:**
- `show ip ospf database` shows `Area 0.0.0.1 [Stub]`, **zero** Type 4 ASBR-Summary LSAs, **zero** Type 5 AS-External LSAs, and a new Type 3 Summary-LSA `0.0.0.0/0` originated by ABR `10.255.0.3`.
- `show ip route ospf` no longer contains `198.51.100.0/24` and instead installs:
  ```text
  O>* 0.0.0.0/0 [110/11] via 10.0.1.13, eth0
  ```
  (metric `11` = Area 1 link cost `10` + ABR default stub summary metric `1`).
- Meanwhile, `docker compose exec r3 vtysh -c "show ip ospf database external"` confirms Area 0 still holds the Type 5 LSA for `198.51.100.0/24`.

---

## Cleanup

```bash
docker compose down -v
```
