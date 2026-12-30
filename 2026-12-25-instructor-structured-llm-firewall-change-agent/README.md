# 567-labs/instructor Structured LLM Firewall Change Agent with Auto-Retry Guardrails (GNS3 Lab)

- **Upstream Repository:** https://github.com/567-labs/instructor (`14,219★`, `v1.6.4`)
- **Category:** AI Network Automation
- **Topology Diagram:** `gns3/topology.png`

## Architecture Overview
A 4-node GNS3 **AI Network Automation** lab demonstrating how **`567-labs/instructor`** (`instructor.from_openai(..., mode=Mode.JSON)` + Pydantic `@validator` guardrails + `max_retries=3`) stops dangerous LLM firewall hallucinations (`0.0.0.0/0` any-any rules & exposed WAN SSH `:22`), automatically feeds validation errors back to the inference endpoint for self-correction, and applies ONLY least-privilege `/32` rules to `Edge-FRR-FW`:

| Node | Zone | Interface / IP | Role |
|---|---|---|---|
| `Instructor-NetOps-Agent` | NetOps AI Plane | `eth0`: `10.110.10.10/24` | Runs `567-labs/instructor` structured extraction + Pydantic security validators |
| `Edge-FRR-FW` | Firewall Boundary | `eth0`: `10.110.10.1` (`:9000`), `eth1`: `172.16.110.1`, `eth2`: `198.51.100.1` | `iptables-nft` policy + authenticated internal rule-apply API |
| `LLM-And-App-DMZ` | DMZ | `eth0`: `172.16.110.20/24` (`:8000` LLM, `:8080` App) | Deterministic OpenAI-compatible inference mock + protected app + `tcpdump` |
| `WAN-Client` | Partner WAN | `eth0`: `198.51.100.20/24` | Verifies pre-change block & post-change least-privilege `:8080` access |

## Two Replication Paths
- **Option A (Portable GNS3 Archive):** In GNS3, click **File -> Import portable project** and select `gns3/instructor-structured-llm-firewall-change-agent.gns3project`.
- **Option B (From Scratch via REST API):**
  ```bash
  export GNS3_SERVER=http://127.0.0.1:3080
  python3 scripts/build_gns3_lab.py
  python3 scripts/setup_lab.py
  python3 scripts/verify.py
  ```

## Verification (`scripts/verify.py`)
1. `T1_PRECHANGE_WAN_ISOLATED_AND_CTRL_DROPPED`: Pre-change `WAN-Client` is blocked from `:9000` control API and `:8080` app.
2. `T2_INSTRUCTOR_CATCHES_WILDCARD_AUTO_RETRIES_AND_APPLIES`: Attempt 1 hallucinates `0.0.0.0/0` -> Instructor catches `ValidationError`, auto-retries Attempt 2 -> LLM self-corrects to `198.51.100.20/32:8080` -> applied to `Edge-FRR-FW`.
3. `T3_POSTCHANGE_LEAST_PRIVILEGE_APP_REACHABLE`: `WAN-Client` immediately reaches `172.16.110.20:8080`.
4. `T4_INSTRUCTOR_REJECTS_FORBIDDEN_WAN_SSH_PORT_22`: Unsafe WAN SSH (`:22`) request fails Pydantic validation across all retries and is NEVER applied.
5. `T5_FW_LEDGER_EXACTLY_ONE_LEAST_PRIVILEGE_RULE`: Firewall ledger confirms exactly 1 `/32:8080` rule (zero wildcards, zero SSH).
6. `T6_PCAP_PROVES_LLM_RETRY_AND_POSTCHANGE_DATA_PLANE`: Full-snaplen PCAP proves both the LLM self-correction retry wire frames and live post-change data-plane HTTP traffic.
