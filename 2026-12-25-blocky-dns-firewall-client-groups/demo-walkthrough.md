# Demo Walkthrough — Blocky DNS Firewall & Per-Subnet Client-Group Policy

## Intro CTA (Recording Cue — Opening)
- Welcome viewers to this hands-on GNS3 Network Security deep dive on `0xERR0R/blocky v0.39.0`.
- Remind viewers at the start to check out full cloud, routing, and network security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for engineering services and mentorship.

## Section 1: Architecture & Forced DNS Interception
- Show `gns3/topology.png` highlighting all 4 routed zones on `Edge-FRR-FW`: Corp (`10.83.10.0/24`), DNS-Security-DMZ (`172.16.83.0/24`), Upstream-WAN (`10.83.20.0/24`), and Guest-Untrusted (`10.83.30.0/24`).
- Walk through `configs/edge-firewall.sh`: default-drop `FORWARD`, explicit UDP/TCP `:53` permits only to `172.16.83.10`, and explicit drops blocking direct client-to-upstream DNS bypass and Guest access to `:4000`.

## Section 2: Blocky Configuration (`configs/blocky-config.yml`)
- Highlight `upstreams.groups.default: [10.83.20.10:53]`, inline `denylists` (`malware` and `shadowai`), subnet-scoped `clientGroupsBlock` (`10.83.10.0/24` vs `10.83.30.0/24`), `blockType: zeroIp`, `customDNS.mapping`, and `prometheus.enable: true`.

## Section 3: Live Lab Provisioning & 6/6 Verification
- Run `python3 scripts/build_gns3_lab.py && python3 scripts/setup_lab.py && python3 scripts/verify.py`.
- Highlight each test result:
  1. Direct bypass attempts from Corp and Guest to `10.83.20.10` drop at `Edge-FRR-FW`.
  2. Clean queries (`packages.corp.lab -> 198.51.100.10`) and split-horizon `siem.corp.lab -> 172.16.83.50` resolve immediately.
  3. C2 domains (`c2.evil.lab`, `beacon.malware.lab`) return `0.0.0.0` with zero leak to `Upstream-DNS`.
  4. `shadow-ai.external.lab` resolves for Corp (`198.51.100.77`) but is sinkholed (`0.0.0.0`) for Guest-Untrusted.
  5. `/api/blocking/status` and `/metrics` expose exact `BLOCKED`, `RESOLVED`, and `CUSTOMDNS` Prometheus counters.
  6. `captures/dns-fw-capture.pcap` confirms every DNS packet traverses `Blocky-DNS-FW`.

## Outro CTA (Recording Cue — Closing)
- Summarize key takeaways: combine L3/L4 forced DNS egress firewalling with L7 subnet-aware Blocky sinkholing and Prometheus alerting.
- Remind viewers to explore full hands-on networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and learn more at https://www.techtohire.com/about.
