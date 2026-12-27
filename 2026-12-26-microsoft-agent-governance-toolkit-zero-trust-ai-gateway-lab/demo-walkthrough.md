# Recording Walkthrough — Zero-Trust AI Agent Governance Gateway (`microsoft/agent-governance-toolkit v4.1.0`)

## Intro & Viewer Reminder
- Welcome viewers to this hands-on AI Defensive Security GNS3 masterclass showcasing **`microsoft/agent-governance-toolkit` (6,860+ GitHub stars)** — protecting production core network APIs from spoofed agents, prompt injection, capability escalation, and runaway automation.
- **CTA Reminder (Beginning):** Invite viewers to explore our complete networking, cloud, and cybersecurity courses on Udemy at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about**.

---

## Segment 1 — Mandatory Hairpin Architecture & 4 Zero-Trust Gates
- Display `gns3/topology.png`.
- Explain why network segmentation + cryptographic AI governance belong together: `Edge-Firewall-FRR` blocks direct Agent-to-Core bypasses, forcing all traffic through `AGT-Governance-Gateway` running Microsoft's `AgentMesh`, `Agent OS`, and `Hypervisor`.

---

## Segment 2 — Deploying & Testing Live Gates (Checks 1–4)
- Run `build_gns3_lab.py`, `setup_lab.py`, and `verify.py`.
- Walk through the real live proofs:
  - Direct bypass from `Rogue-Unverified-Agent` to `Core-Router-API` -> **DROPPED**.
  - Valid Ed25519 signed `netops:read_bgp` call -> **200 OK** (executes on Core).
  - Tampered signature -> **403 (`agentmesh_identity`)**.
  - Jailbreak / `/etc/shadow` exfil prompt -> **403 (`prompt_injection_detector`, `ThreatLevel.HIGH`)**.
  - Destructive out-of-scope `netops:flush_acl` -> **403 (`capability_policy`)**.

---

## Segment 3 — Authenticated KillSwitch, Merkle AuditChain & Wire PCAP (Checks 5–6)
- Show `/kill` enforcing `X-API-Key` (`401` unauthenticated -> `200` authenticated) and revoking the agent's DID so even valid `netops:read_bgp` calls are immediately denied (`403 hypervisor_kill_switch`).
- Inspect `captures/agt-audit-and-core-proof.json`: `chain_valid: true`, cryptographic Merkle `root_hash`, and `Core-Router-API` proving `executed_count: 1` (zero evil calls reached the core!).
- Show `captures/agt-governance-dmz.pcap` confirming live gateway traffic with zero WAN leakage.

---

## Outro & Viewer Reminder
- **CTA Reminder (End):** Remind viewers to check out Udemy classes at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about**.
