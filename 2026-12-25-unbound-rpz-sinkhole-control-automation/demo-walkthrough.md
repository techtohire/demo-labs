# Demo Walkthrough — NLnet Labs Unbound Sinkhole & mTLS `unbound-control` Automation Lab

> **Viewer Note (Intro CTA):** Before we automate Unbound DNS zones and zero-reload threat sinkholes over mTLS, be sure to check out our structured hands-on networking, cloud, and security courses on Udemy at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about** for engineering guides and career resources.

---

## Segment 1: Zero-Reload DNS Automation With Unbound & mTLS `unbound-control`
- **Highlight on screen:** `gns3/topology.png` and `configs/unbound.conf`.
- **Narration cue:** Explain why restarting a busy recursive DNS resolver flushes hot caches and causes latency spikes, whereas `unbound-control` over mutual TLS (`:8953`) pushes new records and threat sinkholes directly into live memory.

## Segment 2: 3-Zone Air-Gapped Lab Deployment
- **Commands:**
  ```bash
  python3 scripts/build_gns3_lab.py
  python3 scripts/setup_lab.py
  ```

## Segment 3: Live 6-Check Verification
- **Command:**
  ```bash
  python3 scripts/verify.py | tee captures/verify-output.txt
  ```
- **Narration cue:** Walk through all 6 verified checks:
  1. Air-gapped OOB DOWN & `Corp-Client → :8953` DROPPED by `Edge-FRR-FW`.
  2. Baseline `portal.corp.lab → 172.16.59.100` & `c2.malware.lab → NXDOMAIN`.
  3. `NetAuto-Controller` authenticates over mTLS `:8953` (`unbound-control status`).
  4. Zero-reload live push adds `canary.corp.lab → 172.16.59.201` AND sinkholes `zero-day.evil.lab → NXDOMAIN`.
  5. `unbound-control stats_noreset` returns live `total.num.queries >= 4`.
  6. Wire PCAP (`captures/unbound-control.pcap`) proves live mTLS `:8953` and UDP `:53` traffic.

---

> **Viewer Note (Outro CTA):** Thanks for following along with this live Unbound DNS automation lab! For deep-dive hands-on courses in networking, cloud architecture, and security engineering, check out our Udemy classes at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about**.
