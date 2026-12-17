# VyOS DMVPN + Babel SD-WAN — six-site dual-hub overlay with latency-aware anycast steering

A complete SD-WAN built from two native VyOS features — **DMVPN** (mGRE +
NHRP Phase 3 + IPsec) as the overlay/underlay machinery and **Babel**
(FRR's babeld, RFC 8966 with the RTT extension) as the latency-aware
routing protocol — across six sites, two hub data centres, and two
independent transports. Babel measures the round-trip time of every
hub adjacency and steers each spoke to its *nearest* data centre for an
anycast service prefix; the design was proven with three measured
failover tests.

**Headline results (all measured, evidence in `evidence/`):**

| Check | Result |
|---|---|
| Babel neighbours | Every spoke: 4/4 hub adjacencies at txcost 96 with measured RTTs; hubs: 10/10 |
| Anycast preference (application-verified) | Oregon → DC1, São Paulo → DC1, Singapore → DC2, Sydney → DC1 — exactly per the latency matrix |
| VIP reachability | 10.100.0.10 answered from every spoke host (ping + HTTP, correct DC page) |
| T1 — hub DC1 killed | ≈13 s of VIP loss at a DC1-preferring spoke, service restored via DC2, DC1's return hitless; DC2-preferring spoke saw **zero** loss |
| T2 — one transport cloud dropped at a spoke | ≈12 s loss, then full service on the surviving cloud; restore hitless |
| T3 — latency injected on the preferred path | DC selection flipped DC1 → DC2 and back with **0% packet loss** |
| Full reboot of all six edges | Fabric re-formed from saved configuration alone; zero unreachable routes |

This lab is the second half of a two-part study. The companion demo
(`2025 ranet global SD-WAN`, strongSwan + standalone babeld) showed
Babel's RTT metric steering an anycast service over a full-mesh IPsec
overlay. This demo asks the same question of a *hub-and-spoke* SD-WAN
built the classic Cisco way — DMVPN — on VyOS, and answers a sharper
question along the way: **what do you do about the parts of the network
Babel cannot measure?** (See "The stub-speaker pattern" below.)

---

## 1. Design

### Sites and roles

| Site | Role | LAN | Edge NBMA (cloud A / B last octet) |
|---|---|---|---|
| DC1 Virginia | Hub | 10.1.0.0/24 | .11 |
| DC2 Frankfurt | Hub | 10.2.0.0/24 | .12 |
| Oregon | Spoke | 10.11.0.0/24 | .13 |
| São Paulo | Spoke | 10.12.0.0/24 | .14 |
| Singapore | Spoke | 10.13.0.0/24 | .15 |
| Sydney | Spoke | 10.14.0.0/24 | .16 |

Underlays: cloud A "Internet" 198.51.100.0/24, cloud B "MPLS"
203.0.113.0/24 (TEST-NET addressing throughout; the two WAN nodes are
plain L2 bridges). Each site has a LAN switch and at least one host;
each DC has an application server (10.1.0.10 / 10.2.0.10) holding the
anycast VIP **10.100.0.10/32** on loopback and serving a page that
names its DC, so steering decisions are visible at the application
layer, not just in route tables.

### The anycast service

Both DC edges originate **10.100.0.0/24** as a connected prefix (a
secondary address 10.100.0.1/24 on the LAN interface — FRR's babeld
redistributes connected prefixes, not bare statics). Every spoke
therefore hears the service prefix from both hubs, at a cost equal to
the *measured* RTT of its adjacency to each hub, and picks the nearer
DC. No policy routing, no weights typed by hand: the latency matrix
below is the only input.

### One-way latency matrix (ms, cloud A; cloud B = +3)

| Pair | ms | Pair | ms |
|---|---|---|---|
| dc1–dc2 | 40 | dc2–sydney | 105 |
| dc1–oregon | 18 | oregon–saopaulo | 65 |
| dc1–saopaulo | 55 | oregon–singapore | 85 |
| dc1–singapore | 48 | oregon–sydney | 95 |
| dc1–sydney | 78 | saopaulo–singapore | 100 |
| dc2–oregon | 38 | saopaulo–sydney | 110 |
| dc2–saopaulo | 92 | singapore–sydney | 45 |
| dc2–singapore | 42 | |

Expected preference from the matrix: Oregon, São Paulo, Sydney are
nearer DC1; Singapore is nearer DC2. (Sydney is the interesting case —
78 vs 105 ms — and it is where the RTT-cost tuning in §4.4 mattered.)

Shaping is applied with `tc`/netem on each edge's WAN interfaces: one
HTB tree per interface, one class per peer NBMA address, a u32 filter
per peer. The boot hook re-applies shaping after every reboot.

### Overlay addressing

| Thing | Value |
|---|---|
| mGRE tunnel addresses, cloud A | 10.255.0.0/24 as /32s (hubs .1/.2, spokes .11–.14) |
| mGRE tunnel addresses, cloud B | 10.255.1.0/24 as /32s |
| Babel p2p leg addresses, cloud A | 10.255.2.0/24 as /32s, consecutive pairs per adjacency |
| Babel p2p leg addresses, cloud B | 10.255.3.0/24 as /32s, same pairing |
| IPsec | IKEv2, AES-256/SHA-256, DH14; one profile (`DMVPN`) bound to every tunnel |
| NHRP | network-id 100 (cloud A) / 101 (cloud B), holdtime 300, Phase 3 `shortcut`/`redirect` |

All keys in the configs are synthetic lab keys (`TTH-DMVPN-LAB-KEY`,
`TTHLAB42`), published deliberately so the lab is reproducible.

---

## 2. The gate-1 finding: Babel cannot ride the mGRE cloud

The original design put Babel directly on the DMVPN tunnels
(tun100/tun101), the way the VyOS documentation's DMVPN examples put
OSPF there. A two-node proof rig (one hub, one spoke, both clouds)
was built first as a gate. NHRP registration worked, IPsec SAs came
up on both clouds, and then Babel failed in a very specific way:

- FRR logged `babeld: send: Invalid argument` on every hello.
- A daemon-independent socket test reproduced it: sending an IPv6
  multicast packet to `ff02::1:6` out of the mGRE tunnel returns
  **EINVAL**, in both the `IPV6_MULTICAST_IF` and `PKTINFO` forms.
  IPv6 *unicast* on the same tunnel queues fine.
- Root cause: this VyOS build arms NHRP multicast replication for
  **IPv4 only** — nftables has a table `ip vyos_nhrp_multicast` and
  no `ip6` counterpart, and zebra programs only the IPv4
  protocol→NBMA neighbour entry. Babel's hellos are IPv6 multicast;
  on an mGRE interface there is simply no replication path for them.

**Fallback (the architecture this demo ships):** the Babel control
plane moves onto **point-to-point GRE legs** — one leg per
hub adjacency per cloud, with a fixed remote NBMA address, bound to
the *same* IPsec profile. A p2p GRE interface has a real neighbour,
so IPv6 multicast works, hellos flow, and the RTT extension measures
each leg. DMVPN stays exactly where it is strong: NHRP registration,
Phase 3 spoke-to-spoke shortcuts, and the encrypted underlay. The two
planes share one IPsec profile and one crypto policy.

Revised gate-1 numbers (hub ↔ one spoke, both clouds): neighbours at
txcost 96 on both legs, measured RTTs 59.8/65.2 ms (hub side) against
a shaped 19/21 ms one-way matrix plus tunnel overhead, service prefix
reachable end to end. Packet captures from the gate are in the
project evidence (`gate1-tun200-babel-hellos.pcap` decodes Babel
hello/IHU over the p2p leg; `gate1-eth0-underlay.pcap` shows ESP on
the wire).

One crypto observation from the full build: because every tunnel
between the same NBMA pair presents identical traffic selectors
(`NBMA/32[gre] === NBMA/32[gre]`), strongSwan keeps **one CHILD_SA
per NBMA pair** and answers the per-tunnel initiates with "existing
duplicate". That single SA carries the mGRE tunnel *and* both p2p
legs for the pair — which is why the legs work even though their
"own" SAs are never created. The settle logs show this verbatim.

---

## 3. The stub-speaker pattern (the point of the demo)

Babel's RTT is a property of a **neighbour adjacency**, never of a
route. A prefix that enters the fabric through a redistributed static
route gets a fixed (here: zero) origin metric — Babel can measure the
path *to the redistributor*, but the leg past it is invisible. The
demo builds both cases side by side:

- **Oregon legacy segment, 10.111.0.0/24 — the fix.** A dedicated
  stub node on the Oregon LAN runs standalone babeld 1.13.1 and
  *speaks Babel itself* on the segment-facing adjacency, originating
  the legacy prefix. The Oregon edge forms a real neighbour with it
  (txcost 96, RTT measured — 0 ms on a local segment, as it should
  be), and the prefix propagates mesh-wide with honest costs: at DC1
  it installs at metric 210, i.e. exactly DC1's measured cost of
  reaching Oregon plus the stub adjacency. Put the speaker where the
  unmeasured leg begins, and there is no unmeasured leg.
- **DC1 legacy segment, 10.112.0.0/24 — the counter-example.** A
  plain router hangs off DC1's LAN; DC1 carries a static route to
  the segment and redistributes it (`redistribute ipv4 static`;
  this build rejects a metric on that command, so the prefix is
  announced at the bare path cost). Oregon installs it at metric
  137 — *identical to the cost of reaching DC1 itself*. Nothing is
  measured past DC1, and nothing in the metric tells you the segment
  even exists. Reachable, yes (verified 3/3 from Oregon); observable,
  no. That contrast is the lesson: **redistribution moves prefixes;
  speakers move measurement.**

Both segments have a real host (10.111.0.10 / 10.112.0.10) and both
were ping-verified end to end (0% loss; the Oregon legacy path shows
ICMP redirects, expected because the edge routes the stub segment
via the stub on the same LAN interface).

---

## 4. How it is configured

Everything is applied from per-node console scripts in `configs/`,
in four passes. VyOS is CLI-first, so the CLI *is* the product
surface here.

### 4.1 Before any config: the interface-mapping fix

The VyOS golden image's `/config/interface-mapping.json` describes
the machine it was built on, not this one — left alone, the NICs
come up as eth2–eth5 and every `eth0`/`eth1` config line lands on an
absent interface. Each node's file is rewritten before first config:
the `hardware` section gets the node's live MACs in adapter order,
and the `interfaces` section gets *this* QEMU layout's udev names
(`eth0=enp2s0`, `eth1=ens1`, `eth2=enp2s2`, `eth3=enp2s3`). Two
traps, both hit and documented: writing MACs alone is not enough
(the udev section drives the rename), and VyOS's console `reboot`
command asks for confirmation — an unanswered prompt means the node
never reboots and the fix never takes. Reboots are done through the
GNS3 API. (`configs/*.fixmap2.console.txt`; the v1 files are the
MAC-only attempt, kept for honesty.)

### 4.2 Base pass (`*.base.console.txt`)

Per edge: hostname; eth0/eth1 = the two NBMA underlays, eth2 = site
LAN gateway (DC edges also take 10.100.0.1/24); tun100/tun101 mGRE
tunnels (/32s, multicast on, MTU 1436); the IPsec profile
(ESP/IKE groups, AES-256/SHA-256/DH14, PSK auth) bound to both
tunnels; NHRP per tunnel — hubs get `multicast dynamic` + `redirect`
+ a static `map` for every other edge, spokes get `shortcut` +
`multicast`/`nhs` entries for both hubs; the SDWAN-OUT prefix-list
and Babel redistribution of connected prefixes; commit/save. Then
the tc shaping script is delivered (base64 chunks — the console
garbles heredocs) and run.

### 4.3 P2P leg pass (`*.p2p.console.txt`)

Per adjacency: a GRE tunnel (tun200+) with the leg /32, fixed
`remote` NBMA, multicast on, bound to the same IPsec profile; a
static interface route to the peer's leg /32; and the Babel block on
the leg interface. Spokes get 4 legs (2 hubs × 2 clouds), hubs get
10 (4 spokes × 2 clouds + hub↔hub × 2). Babel is removed from
tun100/tun101 in this pass — the mGRE cloud carries no Babel, per
the gate-1 finding. After any tunnel change the node restarts FRR
and re-initiates IPsec (the settle pass, `*.settle.console.txt`) —
without that, xfrm policies lapse and GRE crosses in clear, a
gate-1 lesson proven on a capture.

The Babel block is identical on every leg: `type wired`,
split-horizon off (hub-and-spoke needs the hub to re-advertise),
timestamps on, `rtt-min 10`, `max-rtt-penalty 150`, `rtt-decay 42`,
and `rtt-max 260` (see 4.4 — applied as the per-node patch files
`configs/*.rttmax.console.txt` after the p2p pass; the p2p files
themselves still carry the original 120, so apply the patch if you
rebuild).

### 4.4 The rtt-max correction

The design started with `rtt-max 120`. Sydney exposed the flaw: its
hub RTTs are ~160 ms (DC1) and ~215 ms (DC2) — *both* above 120, so
both legs saturated at the maximum penalty, the costs tied, and
Sydney picked DC2 against the matrix. Raising `rtt-max` to 260 puts
both samples back in the linear region (rttcost 90 vs 123) and
Sydney prefers DC1 as designed; ordering on every other pair is
unchanged. Rule of thumb this demo proves: **rtt-max must exceed
the largest RTT you need to *rank*, not the largest you tolerate.**

### 4.5 The distribute-list guard — and its first version's bug

Babel must never announce underlay or tunnel prefixes (the
companion demo's "/32 poison": babeld announcing local addresses
blackholed the underlay). SDWAN-OUT therefore permits only real
site prefixes. The first version permitted *only the node's own*
LAN — which silently filtered the hubs' **transit** announcements,
so spokes could not learn each other's LANs at all. The shipped
list permits all nine site prefixes (6 LANs, the anycast /24, and
the two legacy segments) and nothing else; the poison targets
(underlay /24s, tunnel /32s) stay denied because they are simply
never permitted. The correction was applied to the running nodes
as a patch (`configs/plfix.console.txt`, same file on all six
edges) after the base pass; apply base → plfix → p2p → settle if
you rebuild from the folder.

### 4.6 Debian nodes

WAN bridges: all six adapters enslaved to br0, STP off. Hosts and
servers: address + default gateway; servers add the VIP on loopback
and serve their DC page with `python3 -m http.server`. The Oregon
stub: addresses on both segments, forwarding on, babeld 1.13.1
installed from the Debian package (the golden image ships neither
the package nor the unit — installed from the same staged .debs the
companion demo used, sha256-verified after a console transfer;
note /tmp on this image is wiped at boot, so transfer and install
must happen inside one boot session). Its `/etc/babeld.conf` is
four lines of substance: speak on the LAN interface with the same
RTT parameters, redistribute the legacy /24, `redistribute local
deny` (the /32-poison guard), `redistribute deny`.

---

## 5. Baseline verification (real output)

DC1's neighbour table — all ten legs, finite txcost, RTTs in matrix
order (Oregon cheapest, then DC2, Singapore, São Paulo, Sydney;
cloud B above cloud A on every pair):

```
Neighbour fe80::f874:2cff:fee4:aca8 dev tun200 reach ffff rxcost 96 txcost 96 rtt 47.157 rttcost 50.
Neighbour fe80::f145:7fff:fef1:b779 dev tun201 reach ffff rxcost 96 txcost 96 rtt 52.539 rttcost 58.
Neighbour fe80::f0dd:36ff:fe4f:bc83 dev tun202 reach ffff rxcost 96 txcost 96 rtt 119.722 rttcost 149.
Neighbour fe80::f9a2:47ff:fe76:13bc dev tun203 reach ffff rxcost 96 txcost 96 rtt 127.160 rttcost 150.
Neighbour fe80::f41a:7eff:feca:f780 dev tun204 reach ffff rxcost 96 txcost 96 rtt 104.595 rttcost 128.
Neighbour fe80::f45f:2ff:fef3:50e4 dev tun205 reach ffff rxcost 96 txcost 96 rtt 107.774 rttcost 133.
Neighbour fe80::f8cd:4cff:feb4:83fb dev tun206 reach ffff rxcost 96 txcost 96 rtt 162.106 rttcost 150.
Neighbour fe80::f0b8:1ff:fe3b:5567 dev tun207 reach ffff rxcost 96 txcost 96 rtt 168.717 rttcost 150.
Neighbour fe80::f9bd:65ff:fe11:953c dev tun208 reach ffff rxcost 96 txcost 96 rtt 90.371 rttcost 109.
Neighbour fe80::fda2:b5ff:feaf:b562 dev tun209 reach ffff rxcost 96 txcost 96 rtt 95.324 rttcost 116.
```

(These samples predate the rtt-max change; the ranking, not the
absolute rttcost, is what the matrix predicts. Post-change tables
are in `evidence/verify-*-postreboot.log`.)

Oregon's routing table (excerpt) — near-DC preference, the stub
segment, and the counter-example, all in one view:

```
A>* 10.1.0.0/24   [100/137] via 10.255.2.1, tun200   (DC1 LAN via DC1)
A>* 10.2.0.0/24   [100/191] via 10.255.2.3, tun202   (DC2 LAN via DC2)
A>* 10.100.0.0/24 [100/137] via 10.255.2.1, tun200   (anycast → DC1)
A>* 10.112.0.0/24 [100/137] via 10.255.2.1, tun200   (redistributed static: same 137)
10.111.0.0/24 metric 96 via eth2 neigh fe80::e90:2bff:fe92:0 (installed, from the stub)
```

Application check from every spoke host — ping the VIP, then ask
which DC answers:

| Host | Ping 10.100.0.10 | Page served |
|---|---|---|
| oregon-host | 4/4 | DC1 Virginia |
| saopaulo-host | 4/4 | DC1 Virginia |
| singapore-host | 4/4 | DC2 Frankfurt |
| sydney-host | 4/4 | DC1 Virginia |

Zero `unreachable` proto-babel routes in every edge's FIB.

---

## 6. Failover tests (continuous 1-second probing of the VIP)

**T1 — hub failure.** DC1 edge stopped for 151 s. From Oregon
(DC1-preferring): 421 probes; failures only in the window
stop+0 s … stop+12 s — **≈13 s of service loss**, then the anycast
route re-homed to DC2 and stayed clean for the whole outage. DC1
was restarted; its return produced **zero** further failures (the
re-preference is hitless because the DC2 route remains feasible
throughout). From Singapore (DC2-preferring): **zero failures**
across the entire event — losing the non-preferred hub is a
non-event, which is the point of anycast + measured costs. (Two
isolated failed probes 67 s *before* the stop, during setup, are
in the raw log and are not part of the event window.)

**T2 — transport failure.** The Oregon↔WAN-A GNS3 link was deleted
for 122 s. Failures only in the first ~12 s (Babel neighbour expiry
on the two cloud-A legs); after that, full service on cloud B alone
— routes, VIP, everything — and the link's restore was **hitless**.
Oregon returned to 5 neighbours (4 tunnel + stub).

**T3 — latency steering.** netem delay on the Oregon↔DC1 pair
raised 18 → 120 ms (cloud A) and 21 → 123 ms (cloud B), both ends.
Oregon's measured RTT to DC1 rose to ~226/229 ms (rttcost 129/131
vs DC2's 43/46) and the anycast route flipped to DC2
(`10.100.0.0/24 via 10.255.2.3, tun202`). Delays restored; the route
flipped back to DC1. Across the entire T3 window the probe log
shows **zero failures — 0% loss** through both migrations. This is
the RTT metric doing the job the demo exists to show: no link
failed, nothing was reconfigured in the routing protocol — the
*measurement* changed, so the decision changed.

**Reboot certification.** All six edges stop/started via the API.
The fabric re-formed from saved configuration alone (neighbours,
shaping — visible in the RTTs — prefix-lists, stub adjacency), zero
unreachable routes, preferences intact. Evidence:
`evidence/verify-*-postreboot.log`.

---

## 7. Troubleshooting — everything that actually broke

| # | Symptom | Root cause | Fix |
|---|---|---|---|
| 1 | Babel silent on DMVPN tunnels, `send: Invalid argument` | NHRP multicast replication is IPv4-only in this build; Babel hellos are IPv6 multicast | p2p GRE legs for the Babel plane (§2) |
| 2 | NICs named eth2–eth5, eth0/eth1 config inert | Golden's interface-mapping.json describes its build machine | Rewrite hardware **and** udev sections per node before first config (§4.1) |
| 3 | "Rebooted" nodes never rebooted | VyOS console `reboot` waits for confirmation | Reboot via GNS3 API |
| 4 | Debian scripts failed with "Cannot find device eth0" | The Debian golden uses predictable names (enp2s0, ens1…) | Generate Debian scripts with predictable names |
| 5 | Per-leg IPsec initiates "failed" | One CHILD_SA per NBMA pair already covers all GRE between the pair (identical selectors) | None needed — expected; the shared SA carries the legs (§2) |
| 6 | Spokes couldn't learn each other's LANs | SDWAN-OUT v1 (own-LAN-only) filtered hub transit announcements | Permit all site prefixes (§4.5) |
| 7 | Sydney preferred the farther DC | rtt-max 120 saturated both Sydney RTTs → cost tie | rtt-max 260 mesh-wide (§4.4) |
| 8 | `redistribute ipv4 static metric 200` rejected | This build's CLI takes no metric there | Redistribute without metric; the flat cost *is* the counter-example (§3) |
| 9 | Stub silent: "Unit babeld.service not found" | Golden ships no babeld package at all | Install staged babeld + libb2 .debs (sha256-checked); transfer+install in one boot (/tmp is tmpfs) |
| 10 | GRE in clear after tunnel changes | xfrm policies lapse when tunnels change under a running charon | Settle pass: restart FRR, re-initiate IPsec after any tunnel change |
| 11 | Console sessions wedge / interleave | This GNS3 build's serial consoles stall after a few sessions; a retrying driver can overlap the next one | One driver at a time, killed after use; node stop/start revives a wedged console |

---

## 8. ranet vs DMVPN+Babel — what changed, what didn't

The companion demo (strongSwan + standalone babeld, full mesh)
needed no hubs: every node spoke to every node, and Babel ran on
XFRM interfaces. This demo is the hub-and-spoke world: DMVPN gives
you NHRP-driven shortcuts and a natural hub hierarchy, but its
multicast machinery is IPv4-only, so Babel — an IPv6-multicast
protocol — cannot live on the mGRE cloud and rides p2p legs beside
it. The routing *behaviour* is identical where it matters: measured
RTT costs, near-DC anycast preference, hitless latency steering,
~13 s hub-failure convergence. The stub-speaker lesson is also
identical, because it was never about the overlay: **Babel measures
adjacencies. Give every segment a speaker, or accept that its leg
is invisible.**

---

## 9. Files

- `configs/` — every console script applied, in order: fixmap2 →
  base → plfix (prefix-list correction) → p2p → rttmax patch →
  settle (per edge), `dc1.static` (the counter-example), and the
  twelve Debian node scripts.
- `evidence/` — raw console logs: per-edge neighbour/route
  verification, the settle log showing the shared-SA behaviour,
  failover measurement read-backs (T1/T2/T3), T3 route flips, and
  the post-reboot certification set; `guest-probes/` holds the
  host-side ping/curl captures.
- The GNS3 project is `vyos-dmvpn-babel-sdwan` on the lab server;
  the gate-1 rig (`vyos-gate1`) and its captures are preserved in
  the project workspace.

**Film:** a full narrated walkthrough with animated diagrams was
produced with this lab — see the root README's Labs table for the
video link once uploaded (package delivered for manual upload;
status: **Upload pending**).
