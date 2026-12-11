# BGP Path Selection Lab (FRRouting 10.4.0)

Hands-on Docker lab companion for the lesson **BGP Path Selection Deep Dive: Attributes, Communities, and Route Reflectors**.

## Safety & Addressing Guarantees

- **Zero published host ports**: `docker-compose.yml` contains no `ports:` mappings. All interaction happens locally through `docker exec ... vtysh`.
- **Private & RFC 5737 documentation addressing only**:
  - Inter-router links use RFC 1918 space (`10.10.12.0/29`, `10.10.13.0/29`, `10.10.14.0/29`, `10.10.34.0/29`).
  - Router IDs and advertised prefixes use RFC 5737 documentation blocks (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`).
  - Autonomous System Numbers use RFC 6996 private-use ASNs (`65100` and `65200`).
- **Zero credentials**: No passwords, secrets, or keys appear anywhere in this lab.
- **Pinned official image**: `quay.io/frrouting/frr:10.4.0`.

## Topology

```text
          AS 65100 (Local AS)                         AS 65200 (Remote AS)
  +-------------------------------+         +--------------------------------------+
  |                               |  eBGP   |                                      |
  |  r2 (RID 198.51.100.2)        |  Path A |  r3 (RID 198.51.100.3)               |
  |  Originates:                  | 10.10.13|  Originates: 203.0.113.0/24          |
  |   - 192.0.2.0/24              +---------+--+                                   |
  |   - 198.51.100.0/24           |   .2/.3 |  |                                   |
  |          |                    |         |  | iBGP 10.10.34.0/29 (.2 / .3)      |
  |   iBGP 10.10.12.0/29 (.3/.2)  |         |  |                                   |
  |          |                    |  eBGP   |  |                                   |
  |  r1 (RID 198.51.100.1) -------+---------+--+  r4 (RID 198.51.100.4)            |
  |  Observation & Policy Router  |  Path B |     Originates: 203.0.113.0/24       |
  +-------------------------------+ 10.10.14+--------------------------------------+
                                      .2/.3
```

> **Note on `bgp bestpath compare-routerid`**: By default, FRRouting implements the RFC 5004 oldest-eBGP-route check before comparing Router IDs. In this lab, `bgp bestpath compare-routerid` is enabled so Exercise 1 produces a deterministic Router ID tie-break (`198.51.100.3` beats `198.51.100.4`) regardless of which container finishes starting first.

## Quick Start

```bash
cd lab
docker compose up -d
# Wait ~6 seconds for BGP sessions to reach Established state
docker exec bgp-lab-r1 vtysh -c "show bgp summary"
```

Expected baseline summary on `r1`:

```text
Neighbor        V         AS   MsgRcvd   MsgSent   TblVer  InQ OutQ  Up/Down State/PfxRcd   PfxSnt Desc
10.10.12.3      4      65100         4         4        3    0    0 00:00:06            2        1 r2-ibgp-as65100
10.10.13.3      4      65200         5         5        3    0    0 00:00:07            1        3 r3-ebgp-as65200-path
10.10.14.3      4      65200         5         5        3    0    0 00:00:07            1        3 r4-ebgp-as65200-path
```

---

## Exercise 1 — Observe the Default Best Path and Name the Deciding Step

Inspect how `r1` chooses between the two eBGP paths to `203.0.113.0/24`:

```bash
docker exec bgp-lab-r1 vtysh -c "show bgp ipv4 unicast 203.0.113.0/24"
```

Observed output:

```text
BGP routing table entry for 203.0.113.0/24, version 1
Paths: (2 available, best #1, table default)
  Advertised to peers:
  10.10.12.3 10.10.13.3 10.10.14.3
  65200
    10.10.13.3 from 10.10.13.3 (198.51.100.3)
      Origin IGP, metric 0, valid, external, multipath, best (Router ID)
  65200
    10.10.14.3 from 10.10.14.3 (198.51.100.4)
      Origin IGP, metric 0, valid, external, multipath
```

**Why Path A (`10.10.13.3`, `r3`) won:** Both paths tie on `LOCAL_PREF` (default 100), `AS_PATH` length (1 hop: `65200`), `ORIGIN` (`IGP`), `MED` (`0`), peer type (`external`), and IGP cost (`0`). With `bgp bestpath compare-routerid` enabled, RFC 4271 Section 9.1.2.2(f) breaks the tie by lowest BGP Router ID: `198.51.100.3 < 198.51.100.4`. FRR confirms this directly with `best (Router ID)`.

---

## Exercise 2 — Raise `LOCAL_PREF` with a Route-Map and Watch the Best Path Move

Apply [`route-maps/ex2-r1-local-pref.conf`](route-maps/ex2-r1-local-pref.conf) on `r1` to set `local-preference 200` on routes received from `r4` (`10.10.14.3`):

```bash
docker exec bgp-lab-r1 vtysh -f /lab-route-maps/ex2-r1-local-pref.conf
docker exec bgp-lab-r1 vtysh -c "clear bgp 10.10.14.3 soft in"
docker exec bgp-lab-r1 vtysh -c "show bgp ipv4 unicast 203.0.113.0/24"
docker exec bgp-lab-r2 vtysh -c "show bgp ipv4 unicast 203.0.113.0/24"
```

Observed output on `r1`:

```text
  65200
    10.10.14.3 from 10.10.14.3 (198.51.100.4)
      Origin IGP, metric 0, localpref 200, valid, external, best (Local Pref)
  65200
    10.10.13.3 from 10.10.13.3 (198.51.100.3)
      Origin IGP, metric 0, valid, external
```

Observed output on `r2` (iBGP peer inside AS 65100):

```text
  65200
    10.10.12.2 from 10.10.12.2 (198.51.100.1)
      Origin IGP, metric 0, localpref 200, valid, internal, best (First path received)
```

**Takeaway:** `LOCAL_PREF 200` beats the default `100` at RFC 4271 Phase 1 (`best (Local Pref)`), moving the best path to `r4`, and `LOCAL_PREF 200` propagates over iBGP to `r2` inside AS 65100 (while never being sent to eBGP peers).

---

## Exercise 3 — Change `MED` and Prove When It Does and Does Not Matter

### Part 3a — When MED Does NOT Matter (Earlier Step Already Decided)

Leave `PREFER-R4-LP` (`localpref 200` on `r4`) active, and advertise a much better (lower) MED of `50` from `r3` versus a worse (higher) MED of `500` from `r4`:

```bash
docker exec bgp-lab-r3 vtysh -f /lab-route-maps/ex3-r3-med-50.conf
docker exec bgp-lab-r4 vtysh -f /lab-route-maps/ex3-r4-med-500.conf
docker exec bgp-lab-r3 vtysh -c "clear bgp 10.10.13.2 soft out"
docker exec bgp-lab-r4 vtysh -c "clear bgp 10.10.14.2 soft out"
docker exec bgp-lab-r1 vtysh -c "show bgp ipv4 unicast 203.0.113.0/24"
```

Observed output on `r1`:

```text
  65200
    10.10.14.3 from 10.10.14.3 (198.51.100.4)
      Origin IGP, metric 500, localpref 200, valid, external, best (Local Pref)
  65200
    10.10.13.3 from 10.10.13.3 (198.51.100.3)
      Origin IGP, metric 50, valid, external
```

`r4` still wins despite MED `500` vs `50` because `LOCAL_PREF` (Phase 1) runs before `MED` (Phase 2c).

### Part 3b — When MED DOES Matter (Same Neighboring AS, Earlier Steps Tied)

Remove the `PREFER-R4-LP` route-map on `r1` so both paths tie on `LOCAL_PREF`, `AS_PATH`, and `ORIGIN`. Because both `r3` and `r4` are in the **same neighboring AS (`65200`)**, MED is now compared:

```bash
docker exec bgp-lab-r1 vtysh \
  -c "configure terminal" \
  -c "router bgp 65100" \
  -c "address-family ipv4 unicast" \
  -c "no neighbor 10.10.14.3 route-map PREFER-R4-LP in"
docker exec bgp-lab-r1 vtysh -c "clear bgp 10.10.14.3 soft in"
docker exec bgp-lab-r1 vtysh -c "show bgp ipv4 unicast 203.0.113.0/24"
```

Observed output on `r1`:

```text
  65200
    10.10.13.3 from 10.10.13.3 (198.51.100.3)
      Origin IGP, metric 50, valid, external, best (MED)
  65200
    10.10.14.3 from 10.10.14.3 (198.51.100.4)
      Origin IGP, metric 500, valid, external
```

### Part 3c — Flip the Best Path Using Only MED

Lower `r4`'s outbound MED from `500` to `10` (beating `r3`'s MED `50`):

```bash
docker exec bgp-lab-r4 vtysh -f /lab-route-maps/ex3-r4-med-10.conf
docker exec bgp-lab-r4 vtysh -c "clear bgp 10.10.14.2 soft out"
docker exec bgp-lab-r1 vtysh -c "show bgp ipv4 unicast 203.0.113.0/24"
```

Observed output on `r1`:

```text
  65200
    10.10.14.3 from 10.10.14.3 (198.51.100.4)
      Origin IGP, metric 10, valid, external, best (MED)
  65200
    10.10.13.3 from 10.10.13.3 (198.51.100.3)
      Origin IGP, metric 50, valid, external
```

> **Remember the RFC 4271 same-AS rule:** MED only worked in Parts 3b and 3c because both `r3` and `r4` belong to neighboring AS `65200`. If `r3` and `r4` were in two different neighboring ASes, FRR would skip the MED step by default unless `bgp always-compare-med` were configured.

---

## Exercise 4 — Tag a Route with a Community and Match It in a Route-Map

Remove `r3`'s MED map, tag `203.0.113.0/24` outbound on `r4` with RFC 1997 community `65200:200`, and match `65200:200` on `r1` to set `local-preference 250`:

```bash
docker exec bgp-lab-r3 vtysh \
  -c "configure terminal" \
  -c "router bgp 65200" \
  -c "address-family ipv4 unicast" \
  -c "no neighbor 10.10.13.2 route-map SET-MED-50 out"
docker exec bgp-lab-r4 vtysh -f /lab-route-maps/ex4-r4-tag-community.conf
docker exec bgp-lab-r1 vtysh -f /lab-route-maps/ex4-r1-match-community.conf
docker exec bgp-lab-r3 vtysh -c "clear bgp 10.10.13.2 soft out"
docker exec bgp-lab-r4 vtysh -c "clear bgp 10.10.14.2 soft out"
docker exec bgp-lab-r1 vtysh -c "clear bgp * soft in"
docker exec bgp-lab-r1 vtysh -c "show bgp ipv4 unicast 203.0.113.0/24"
```

Observed output on `r1`:

```text
  65200
    10.10.14.3 from 10.10.14.3 (198.51.100.4)
      Origin IGP, metric 0, localpref 250, valid, external, best (Local Pref)
      Community: 65200:200
  65200
    10.10.13.3 from 10.10.13.3 (198.51.100.3)
      Origin IGP, metric 0, valid, external
```

---

## Exercise 5 — Set `NO_EXPORT` and Prove the Route Stays Inside the AS

First confirm that `r3` (in AS 65200) currently receives `192.0.2.0/24` from AS 65100:

```bash
docker exec bgp-lab-r3 vtysh -c "show bgp ipv4 unicast 192.0.2.0/24"
```

Now tag `192.0.2.0/24` outbound on `r2` with RFC 1997 well-known community `no-export` (`0xFFFFFF01`), leaving `198.51.100.0/24` untagged as a control prefix:

```bash
docker exec bgp-lab-r2 vtysh -f /lab-route-maps/ex5-r2-no-export.conf
docker exec bgp-lab-r2 vtysh -c "clear bgp 10.10.12.2 soft out"
docker exec bgp-lab-r1 vtysh -c "show bgp ipv4 unicast 192.0.2.0/24"
docker exec bgp-lab-r3 vtysh -c "show bgp ipv4 unicast 192.0.2.0/24"
docker exec bgp-lab-r3 vtysh -c "show bgp ipv4 unicast 198.51.100.0/24"
docker exec bgp-lab-r4 vtysh -c "show bgp ipv4 unicast 192.0.2.0/24"
```

Observed output on `r1` (inside AS 65100):

```text
BGP routing table entry for 192.0.2.0/24, version 11
Paths: (1 available, best #1, table default, not advertised to EBGP peer)
  Not advertised to any peer
  Local
    10.10.12.3 from 10.10.12.3 (198.51.100.2)
      Origin IGP, metric 0, localpref 100, valid, internal, best (First path received)
      Community: no-export
```

Observed output on `r3` and `r4` (outside in AS 65200):

```text
# 192.0.2.0/24 on r3 and r4:
% Network not in table

# Control prefix 198.51.100.0/24 on r3 (still advertised across eBGP):
BGP routing table entry for 198.51.100.0/24, version 3
Paths: (2 available, best #1, table default)
  65100
    10.10.13.2 from 10.10.13.2 (198.51.100.1)
      Origin IGP, valid, external, best (Peer Type)
```

---

## Reset or Tear Down the Lab

```bash
# Reset all routers to clean baseline configs:
docker compose restart

# Stop and remove all containers and networks:
docker compose down -v
```
