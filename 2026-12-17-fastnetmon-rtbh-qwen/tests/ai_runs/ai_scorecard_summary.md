# AI Incident Summary & Deterministic Scorecard Results

All runs below executed `client/incident_ai.py` live against the local OpenAI-compatible `qwen4-35b-a3b` endpoint (`chat_template_kwargs: {"enable_thinking": false}`, `response_format: {"type": "json_object"}`, `temperature: 0.0`) using the frozen real E2E evidence bundle in `~/fn-lab/tests/e2e_evidence/` captured during the live VyOS 1.5 + FRR 8.4.4 + FastNetMon 1.2.6 + GoBGP 3.23.0 RTBH test.

## Run Summary

| Run | UTC Timestamp | Model | Latency (s) | Prompt Tokens | Cached Tokens | Completion Tokens | Score | Mismatches | Artifact |
|---|---|---|---:|---:|---:|---:|---|---|---|
| 1 | 2026-12-17T13:52:46Z | `qwen4-35b-a3b` | 23.332 | 7,545 | 0 | 180 | **9/9 (100.0%)** | None (0) | `run_1.json` |
| 2 | 2026-12-17T13:53:11Z | `qwen4-35b-a3b` | 4.679 | 7,545 | 7,541 | 180 | **9/9 (100.0%)** | None (0) | `run_2.json` |
| 3 | 2026-12-17T13:53:16Z | `qwen4-35b-a3b` | 4.723 | 7,545 | 7,541 | 180 | **9/9 (100.0%)** | None (0) | `run_3.json` |

- **Mean latency**: `10.911s` across all 3 runs (`23.332s` cold prompt prefill; `4.701s` average with warm prefix cache).
- **Determinism**: All 3 runs produced identical JSON outputs (`180` completion tokens, `9/9` factual matches, `0` mismatches).

## Field-by-Field Scorecard (Identical Across Runs 1–3)

| # | Field | Deterministic Ground Truth | LLM Output | Verdict | Note |
|---|---|---|---|---|---|
| 1 | `victim_ip` | `198.51.100.100` | `198.51.100.100` | `PASS` | Exact IPv4 match |
| 2 | `attack_type_protocol` | `udp` | `udp` | `PASS` | Protocol match (`Attack protocol: udp` / `udp_flood`) |
| 3 | `peak_pps` | `725` | `725` | `PASS` | Exact integer match |
| 4 | `peak_mbps` | `7` | `7` | `PASS` | Exact numeric match |
| 5 | `top_sources` | `["10.20.0.10"]` | `["10.20.0.10"]` | `PASS` | Exact set match (50 sampled packets + Flow dump) |
| 6 | `action_taken` | `ban` | `ban` | `PASS` | Action match |
| 7 | `bgp_prefix` | `198.51.100.100/32` | `198.51.100.100/32` | `PASS` | Exact CIDR match |
| 8 | `bgp_community` | `65535:666` | `65535:666` | `PASS` | Correctly mapped GoBGP/FRR `blackhole` to RFC 7999 `65535:666` |
| 9 | `mitigation_verified` | `true` | `true` | `PASS` | Exact boolean match (router blackhole installed + victim ping 100% loss) |

## Mismatches Recorded

- **Run 1**: None (0/9 mismatches).
- **Run 2**: None (0/9 mismatches).
- **Run 3**: None (0/9 mismatches).

## Qualitative Next Steps Returned by LLM

1. Investigate the source of the UDP flood from `10.20.0.10` and determine whether it is a compromised host or a misconfigured test tool.
2. Review FastNetMon detection thresholds and consider tuning to reduce false positives in the lab environment.
3. Verify that the RTBH route is properly withdrawn after the attack subsides and confirm victim reachability is restored.

## Tooling Self-Checks

- **Negative Judge Check**: Verified `judge_report()` scores `0/9` (catching all 9 mismatches) when given deliberately corrupted values across all 9 fields.
- **Secret Redaction Check**: Verified `_build_redactor()` scrubs `LLM_BASE_URL`, host, and `LLM_API_KEY` into `[REDACTED_URL]`, `[REDACTED_HOST]`, and `[REDACTED_KEY]`.
- **Zero Secret Leak Scan**: Confirmed neither `LLM_BASE_URL` nor `LLM_API_KEY` appears anywhere in `.env.example`, `prompts/PROMPTS.md`, `client/*.py`, or `tests/ai_runs/*`.
