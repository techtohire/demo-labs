# Recording Walkthrough — Cisco IOS XRd 26.1.1 MPLS L3VPN Multi-Tenant Isolation Lab

## Opening CTA
Welcome viewers and remind them to check out hands-on networking courses on Udemy at https://www.udemy.com/user/ccai/, and mention that at https://techtohire.com (https://www.techtohire.com/about) we offer consulting services — send a request if you need help and we will get back to you as soon as possible. Position this cleanly as our **first hands-on MPLS L3VPN lab build** building on our existing MPLS Fundamentals deep-dive lecture.

## Step-by-Step On-Screen Walkthrough
1. **Core Concepts Flowchart:** VRF separation, Route Distinguisher (RD) vs Route Target (RT), 2-label MPLS stack (outer LDP transport + inner MP-BGP VPNv4 service + Penultimate Hop Popping), BGP-free P core, and IOS-XR atomic `commit`/`rollback`.
2. **Config Files Walkthrough:** Walk line-by-line through `configs/pe1-iosxr.cfg`, `configs/p-core-iosxr.cfg`, and `configs/pe2-iosxr.cfg`.
3. **Baseline & Overlapping-IP Proof (`clip_s04_00`, `clip_s04_01`):** Verify Cisco IOS XRd `26.1.1`, LDP neighbor `10.255.0.2:0`, MP-BGP VPNv4 peer `10.255.0.3`, and `P-Core show route ipv4` proving **0** customer `10.99.x.x` routes. Run `curl http://10.99.2.10` from BOTH `tenant-red-a` (`10.99.1.10`) and `tenant-blue-a` (`10.99.1.10`) -> distinct `TENANT_RED_SITE_B` vs `TENANT_BLUE_SITE_B` responses!
4. **2-Label MPLS Stack & Wire Capture (`clip_s05_00`, `clip_s05_01`):** Show `PE-1 show bgp vpnv4 unicast labels` (`24003` RED / `24004` BLUE), `P-Core show mpls forwarding` (`24000`/`24001` Pop + switching byte counters), and live `tcpdump mpls` wire capture proving 2-label forward `(label 24001) (label 24003 [S])` and PHP-popped single-label return `(label 24003 [S])`!
5. **Route-Target Fault, Troubleshooting & Atomic Rollback (`clip_s06_00`, `clip_s06_01`):** Change `PE-2` VRF `RED` export RT to `65000:999`. Show `tenant-red-a` fails (`rc=7`) while `tenant-blue-a` stays `100%` unaffected (`TENANT_BLUE_SITE_B`). Diagnose via `PE-1 show route vrf RED` and `PE-2 show running-config vrf RED`. Execute `rollback configuration last 1` on `PE-2` (completes in 1 second) and verify `TENANT_RED_SITE_B` returns immediately!
6. **Light-Theme MPLS L3VPN Audit Portal (`clip_s07_00`, `clip_s07_01`):** Review overlapping-IP tenant matrix, BGP-free P-Core RIB, 2-label wire capture, and rollback output.
7. **Knowledge Check (5 Questions) & Closing CTA:** Present 5 questions and close with Udemy (`https://www.udemy.com/user/ccai/`) and TechToHire consulting (`https://techtohire.com` / `https://www.techtohire.com/about`).
