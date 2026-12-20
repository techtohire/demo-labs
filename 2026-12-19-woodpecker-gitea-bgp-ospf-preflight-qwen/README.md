# Automated BGP/OSPF Pre-Flight CI Gate (Woodpecker CI + Gitea + Real GNS3 FRR + Local Qwen4-35B-A3B)

**Video:** [YouTube](https://youtu.be/O8ewouJ4F9Y)

Hands-on defensive Network CI/CD lab demonstrating a 3-stage automated BGP and OSPF pre-flight gate:

1. **Stage 1 — Static Policy Lint (`scripts/lint_policy.py`):** Validates OSPF Area 0 symmetry across `core-r1` and `edge-r2`, `passive-interface` hygiene, eBGP ASN pairs (`65100` / `65200`), `bgp ebgp-requires-policy`, and prefix-list route-leak guards (blocks `0.0.0.0/0 le 32` and internal underlay exports).
2. **Stage 2 — Live GNS3 FRR 8.4.4 Verification (`scripts/gns3_preflight.py` + `preflight_bridge.py`):** Stages candidate configs onto 3 real FRR 8.4.4 routers in GNS3 (`core-r1`, `edge-r2`, `peer-r3`), verifies OSPF `Full` adjacencies, iBGP/eBGP `Established` sessions, and exact BGP RIB prefixes, and automatically rolls back to baseline if any check fails.
3. **Stage 3 — Grounded Local Qwen4-35B-A3B Risk Review (`scripts/qwen_review.py`):** Produces strict JSON `APPROVE` or `BLOCK` verdicts with calibrated risk scores grounded only in observed configs, lint findings, and live `vtysh` checks, posting formatted review comments directly onto Gitea pull requests.

## Topology (Real FRR 8.4.4 Routers in GNS3)

- **AS 65100:** `core-r1` (`lo 10.255.0.1/32`, `eth0 10.10.12.1/30`) <-> `edge-r2` (`lo 10.255.0.2/32`, `eth0 10.10.12.2/30`, `eth1 10.20.23.1/30`) — OSPF Area 0 underlay + iBGP (`update-source lo`, `next-hop-self`)
- **AS 65200:** `peer-r3` (`lo 10.255.0.3/32`, `eth0 10.20.23.2/30`, originates `10.200.0.0/24`) — filtered eBGP peering with `edge-r2` (`PL-EXPORT-AS65100` / `RM-TO-AS65200` and `PL-IMPORT-AS65200` / `RM-FROM-AS65200`)

## Observed End-to-End Scenarios

| Scenario | Woodpecker Pipeline | Static Lint | Live GNS3 FRR | Local Qwen4-35B-A3B | Outcome |
| --- | --- | --- | --- | --- | --- |
| **PR #1** (`10.100.2.0/24`) | #5 (PR), #7 (main) | PASS (0 findings) | PASS (16/16) | `APPROVE` (Risk 10/100) | Merged cleanly |
| **PR #2 Broken** (`af9df1f105`: OSPF Area 10, AS 65299, `0.0.0.0/0 le 32`) | #11 (PR) | FAIL (4 CRITICAL) | FAIL (4/16, auto-rolled back) | `BLOCK` (Risk 95/100) | Merge blocked + PR comment |
| **PR #2 Fixed** (`56e20bc5a2`: Area 0, AS 65200, strict `10.100.3.0/24`) | #16 (PR), #17 (main) | PASS (0 findings) | PASS (18/18) | `APPROVE` (Risk 15/100) | Merged cleanly |

## Quick Start

1. Copy `.env.example` to `.env` and configure your local Gitea OAuth2 client/secret and API tokens; place your local Qwen OpenAI-compatible endpoint in `~/.secrets/qwen.env` (`chmod 600`).
2. Start Gitea (`127.0.0.1:3100`) and Woodpecker CI (`127.0.0.1:8100`):
```bash
docker compose up -d
```
3. Build the 3-router FRR 8.4.4 topology in GNS3 (`core-r1`, `edge-r2`, `peer-r3`) with `show_interface_labels: true` and save container IDs to `gns3_meta.json`.
4. Start the local verification bridge:
```bash
python3 preflight_bridge.py
```
5. Push `configs/`, `scripts/`, and `.woodpecker.yml` to your Gitea repo, activate the repo in Woodpecker CI, open pull requests, and run the 46-check Independent Deterministic Judge:
```bash
python3 judge.py
```

## Resources

- Courses: https://learn.techtohire.com
- Free Daily Quiz: https://quiz.techtohire.com
- Need help with any topic related to this lab? Submit a request at https://www.techtohire.com/about
