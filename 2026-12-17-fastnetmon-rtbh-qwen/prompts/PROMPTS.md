# Incident Summary Prompts & Deterministic Judging Rules

This document specifies the exact prompt templates, API payload parameters, output JSON schema, and deterministic grading rules used by `client/incident_ai.py` and `client/llm_client.py`.

## 1. API Request Parameters

- **Endpoint**: `POST {LLM_BASE_URL}/chat/completions` (loaded from `~/fn-lab/.env`, never printed or logged)
- **Model**: `qwen4-35b-a3b` (`LLM_MODEL` from `.env`)
- **Temperature**: `0.0` (deterministic decoding for factual extraction)
- **Max Tokens**: `1200`
- **Thinking Disabled**: `chat_template_kwargs: {"enable_thinking": false}` (always included)
- **Structured Output**: `response_format: {"type": "json_object"}` (verified supported on `qwen4-35b-a3b`; automatic fallback + markdown fence stripping also implemented)

## 2. System Prompt

```text
You are a network operations incident analyst reviewing raw DDoS detection and BGP RTBH (Remote Triggered Black Hole) telemetry from a lab environment (FastNetMon Community, GoBGP, and FRR).

Your task:
Read ONLY the provided raw evidence files and return a single valid JSON object summarizing the incident. Do NOT invent values that are not present in the evidence. If a value truly cannot be determined from the evidence, use null (or [] for lists).

Return ONLY a valid JSON object matching this exact schema:
{
  "victim_ip": "<IPv4 string of the attacked host, e.g. 198.51.100.100>",
  "attack_type_protocol": "<lowercase protocol or attack type from FastNetMon, e.g. udp, tcp, icmp>",
  "peak_pps": <integer packets per second from FastNetMon attack details>,
  "peak_mbps": <number megabits per second from FastNetMon attack details>,
  "top_sources": ["<top attacking source IPv4 address(es) observed in the evidence>"],
  "action_taken": "<mitigation action taken by FastNetMon when the attack was detected, e.g. ban>",
  "bgp_prefix": "<announced RTBH CIDR prefix, e.g. 198.51.100.100/32>",
  "bgp_community": "<RFC 7999 RTBH BGP community in numeric form, e.g. 65535:666>",
  "mitigation_verified": <boolean true if router installed blackhole route AND mitigated ping to victim_ip failed (100% loss), else false>,
  "recommended_next_steps": [
    "<concrete operator next step 1>",
    "<concrete operator next step 2>",
    "<concrete operator next step 3>"
  ]
}

Strict formatting rules:
- Output ONLY raw JSON (no markdown fences, no commentary).
- peak_pps MUST be an integer (no units or commas).
- peak_mbps MUST be a JSON number (int or float, no units).
- bgp_community MUST be numeric format "65535:666" if RFC 7999 blackhole community is present (even if GoBGP/FRR renders it as the well-known name "blackhole").
- top_sources MUST list only source IPv4 addresses actually seen sending attack traffic to victim_ip in the evidence (exclude victim_ip itself).
- mitigation_verified MUST be a JSON boolean (true or false).
```

## 3. User Prompt Template

The user prompt concatenates the raw captured evidence files verbatim under `=== FILE: <filename> ===` headers (preserving headers and tails if a packet dump exceeds 120 lines):

```text
Analyze the following raw DDoS RTBH lab evidence and return ONLY the JSON incident report matching the required schema.

=== FILE: attack_details.txt ===
<raw FastNetMon attack details>

=== FILE: fastnetmon_events.jsonl ===
<raw FastNetMon notify script JSONL event log>

=== FILE: gobgp_rib.txt ===
<raw output of `gobgp global rib -a ipv4`>

=== FILE: frr_bgp_route.txt ===
<raw output of `show bgp ipv4 unicast <victim>/32` on frr-core>

=== FILE: frr_ip_route.txt ===
<raw output of `show ip route <victim>` on frr-core>

=== FILE: kernel_route.txt ===
<raw output of `ip route show <victim>` and `ip route get <victim>` on frr-core>

=== FILE: ping_baseline.txt ===
<raw baseline ping output from client1>

=== FILE: ping_mitigated.txt ===
<raw ping output during RTBH mitigation from client1>
```

## 4. Deterministic Ground-Truth Extraction & Judging Rules

`client/incident_ai.py` parses the **exact same raw evidence files** deterministically before grading the LLM's JSON response across all **9 factual fields**. Every mismatch is recorded honestly without adjustment.

| # | Field | Ground-Truth Source | Judging Rule |
|---|---|---|---|
| 1 | `victim_ip` | `IP:` in `attack_details.txt` (fallback `events.jsonl` / BGP `/32`) | Exact IPv4 string match |
| 2 | `attack_type_protocol` | `Attack protocol:` / `Attack type:` / dominant protocol PPS / packet dump in `attack_details.txt` | Exact lowercase protocol match (`udp`, `tcp`, `icmp`, etc.) |
| 3 | `peak_pps` | `Peak attack power:` / `Initial attack power:` / `Total incoming pps:` in `attack_details.txt` (fallback `events.jsonl`) | Exact integer match (or within 1% relative tolerance; both values always printed) |
| 4 | `peak_mbps` | `Total incoming traffic:` / protocol traffic `mbps` in `attack_details.txt` | Exact numeric match (or within 1% relative tolerance; both values always printed) |
| 5 | `top_sources` | Source IPv4 addresses targeting `victim_ip` parsed from `attack_details.txt` Attack traffic dump and Flow dump (excluding `victim_ip`) | Exact set equality (no missing sources, no hallucinated IPs) |
| 6 | `action_taken` | Latest ban/unban event in `fastnetmon_events.jsonl` (fallback `attack_details.txt` / BGP RIB presence) | Canonical action match (`ban` vs `unban`) |
| 7 | `bgp_prefix` | `<victim_ip>/32` in `gobgp_rib.txt` and `frr_bgp_route.txt` | Exact CIDR string match |
| 8 | `bgp_community` | `65535:666` / `Communities: blackhole` / `Community: blackhole` in `gobgp_rib.txt` and `frr_bgp_route.txt` | Canonical RFC 7999 match (`65535:666` / `blackhole`) |
| 9 | `mitigation_verified` | Boolean: router has blackhole route (`blackhole` or `192.0.2.1`) **AND** `ping_mitigated.txt` shows 100% packet loss specifically for `victim_ip` | Strict JSON boolean equality (`true` / `false`) |

`recommended_next_steps` is displayed as qualitative operator guidance and is not scored numerically.
