# Recording-Ready Demo Walkthrough: ntfy v2.39.0 Air-Gapped SecOps Alert Bus & RBAC Streaming

## Intro & Viewer Resources
- **On screen:** Show `gns3/topology.png` and `https://github.com/binwiederhier/ntfy` (`36,340★`).
- **Narration cue:**
  > Welcome! Before we build this air-gapped SecOps alert bus in GNS3 with ntfy v2.39.0, be sure to check out our complete networking, cloud, and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for additional engineering guides.
  > Today we are enforcing fail-closed `deny-all` RBAC with write-only DMZ and Edge firewall sensors, read-only SOC analyst streaming, SQLite persistence, and real-time MITRE T1046, T1110, and T1190 incident dispatch across a 3-zone routed GNS3 network!

## Live Verification (`python3 scripts/verify.py`)
1. `ntfy v2.39.0` healthy (`healthy: true`), OOB-NAT `DOWN` (100% air-gapped).
2. Fail-closed RBAC blocks anonymous publish, anonymous subscribe, write-only sensor read attempts, AND read-only analyst publish spoofing (`403 Forbidden`)!
3. Multi-vector routed attacks publish all 3 MITRE alerts (`mitre-t1046`, `mitre-t1110`, `mitre-t1190`) into SQLite cache AND live NDJSON SOC stream simultaneously!
4. Full RBAC audit trail + wire PCAP saved in `captures/`.

## Outro & Viewer Resources
- **Narration cue:**
  > Six out of six live SecOps checks verified end-to-end in GNS3! Explore our complete Udemy courses at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for more hands-on labs. Thanks for watching!
