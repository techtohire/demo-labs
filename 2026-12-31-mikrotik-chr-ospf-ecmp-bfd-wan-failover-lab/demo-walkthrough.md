# Recording Walkthrough — MikroTik CHR 7.25.1 Underlay Dual-WAN OSPF ECMP & Native BFD Failover

## Opening CTA
Welcome viewers and invite them to check out our hands-on networking and security courses on Udemy at https://www.udemy.com/user/ccai/, and mention that at https://techtohire.com (https://www.techtohire.com/about) we offer network and security consulting services — send a request if you need help and we will get back to you as soon as possible.

## Framing Contrast
Explicitly clarify how this lab differs from other convergence demos on the channel:
- **EVPN-VXLAN Leaf-Spine** covers data-center overlay/underlay fabric convergence.
- **WireGuard VyOS Failover** runs OSPF and BFD *inside* encrypted WireGuard overlay tunnels.
- **FRR OSPF+BFD** covers Linux software routing.
- **This lab** proves **MikroTik RouterOS 7.25.1 underlay dual-WAN failover** across transparent Layer-2 ISP bridges (`ISP-Primary` and `ISP-Backup`) where a real silent carrier blackhole keeps `ether1` physically `RUNNING`.

## Step-by-Step On-Screen Walkthrough
1. **Core Concepts Flowchart:** Explain OSPF Hello/Dead timers (10s / 40s), why carrier-level L1 detection misses silent upstream L2 blackholes, RouterOS 7 `/routing/ospf/interface-template` + native `/routing/bfd/configuration`, and symmetric `DAo+` ECMP.
2. **Config Files Walkthrough:** Walk line-by-line through `configs/mt-branch-r1.rsc`, `configs/mt-hq-r2.rsc`, and `configs/ecmp-and-silent-fault.sh`.
3. **Baseline Proof (`clip_s04_00`):** Confirm RouterOS `7.25.1` on `MT-Branch-R1`, two `Full` OSPF neighbors (`ether1` cost 10, `ether2` cost 20), primary FIB route via `10.70.1.2%ether1`, and `0%` ping loss (`1.54 ms` avg).
4. **Run 1 — No BFD Silent Blackhole (`clip_s05_00`):** Drop `br0` on `ISP-Primary`. Show `ether1` stays `R RUNNING` while pings blackhole for **`38.64 seconds`** (**`185` lost pings**, `seq 13 -> 199`) until OSPF's 40-second dead timer shifts traffic to `ether2`.
5. **Run 2 — RouterOS 7 Native BFD (`clip_s05_01`):** Restore `ISP-Primary`, enable BFD (`min-tx=300ms min-rx=300ms multiplier=3`, `use-bfd=yes`), confirm both BFD sessions are `U state=up` (`hold-time=900ms`), and inject the identical silent drop. Measured outage plunges to **`2,905 milliseconds` (`2.90 seconds`, `13` lost pings)** — **`13.3×` faster**!
6. **Live Troubleshooting (`clip_s06_00`):** While `ISP-Primary` is down, correlate `/routing/ospf/neighbor/print`, `/routing/bfd/session/print`, and `/ip/route/print` showing `ether2` carrying traffic cleanly while `ether1` carrier remains `RUNNING`.
7. **Recovery & Symmetric ECMP Rollback (`clip_s06_01`):** Bring `ISP-Primary` back up (`0` lost pings hitless failback), equalize `ether2` to `cost=10` on both routers, verify both `DAo+` ECMP gateways active and `0%` ping loss (`1.18 ms` avg).
8. **Light-Theme Benchmark Portal (`clip_s07_00`, `clip_s07_01`):** Review the side-by-side convergence benchmark (`38.64 s` vs `2,905 ms`, `13.3×` faster) and live RouterOS 7 OSPF + `DAo+` ECMP proofs.
9. **Knowledge Check (5 Questions) & Closing CTA:** Present 5 multiple-choice questions with pause prompts and technical rationales, then close with the Udemy (`https://www.udemy.com/user/ccai/`) and TechToHire consulting (`https://techtohire.com` / `https://www.techtohire.com/about`) CTAs.
