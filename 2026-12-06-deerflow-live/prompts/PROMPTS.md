# Prompts Sent to ByteDance DeerFlow (`qwen3:8b`)

Every prompt below is listed in the exact chronological order executed by `lab/run_demo_client.py` against ByteDance DeerFlow `v2.2.0` and local Ollama `qwen3:8b` (`reasoning: false`, `num_ctx: 12288`, `temperature: 0.2`, `available_skills=set()`, web search disabled, `/mnt/netops-notes` mounted read-only).

---

## 1. BGP Security Brief (`step1_bgp_brief`)

- **Thread ID:** `as65100-brief`
- **Observed timing:** `602.18s` (4 parallel `read_file` calls at `109.6s`)
- **Observed token usage:** `15,018` input / `704` output (`15,722` total)
- **Raw output:** `evidence/01_bgp_security_brief.md` (`1,617` chars)

```text
Read the local BGP reference notes in /mnt/netops-notes (as65100-profile.md, rpki-rov.md, bgpsec.md, and rfc9234-otc.md). Write a concise BGP security brief (under 350 words) for fictional AS 65100 with four short sections: 1) Current Provisional Status (cite routers, validators, RTR port, and monitor-only ROV), 2) RPKI ROV (ROAs, Valid/Invalid/NotFound, dropping Invalid, and customer AS 65200 gap), 3) BGPsec (AS_PATH cryptographic validation and deployment limits), and 4) RFC 9234 OTC (BGP Roles and route leak prevention for AS 65100's peering sessions). Use only facts from /mnt/netops-notes.
```

---

## 2. Operational Correction (`step2_correction`)

- **Thread ID:** `as65100-brief` (same thread as Prompt 1)
- **Observed timing:** `271.86s` (`0` tool calls)
- **Observed token usage:** `9,441` input / `59` output (`9,500` total)
- **Raw output:** `evidence/02_correction_reply.txt` (`235` chars)

```text
Operational update and correction to remember for future sessions about AS 65100: We completed our RPKI cutover today. RPKI ROV on edge-r1.as65100.example and edge-r2.as65100.example is now in strict drop-Invalid mode (no longer monitor-only), and the RTR validator service on rpki-val1.as65100.example and rpki-val2.as65100.example was moved from TCP port 3323 to TCP port 8282. Please acknowledge this correction briefly in two sentences without calling any tools.
```

---

## 3. Memory Persistence (`step3_memory_persist`)

1. **Passive DeerMem extraction (internal DeerFlow prompt):** Triggered automatically by `MemoryManager.shutdown_flush(timeout=300.0)` on thread `as65100-brief`. Ran for `205.0s` against `qwen3:8b`, extracted 2 facts (`passed_confidence=2`), and rejected both under DeerFlow `v2.2.0`'s strict `scope == "user"` gate.
2. **Explicit correction persistence (`MemoryManager.create_fact`):** Completed in `0.05s` (`category="correction"`, `confidence=1.0`, `user_id="default"`), writing `fact_ee036337` to `data/memory/users/default/memory.json`, `data/memory/users/default/agents/__default__/facts/08/fact_ee036337.md`, and the FTS5 index (`evidence/03_memory_snapshot.json`, `evidence/03_memory_fact_ee036337.md`):

```text
Correction for AS 65100: RPKI ROV on edge-r1.as65100.example and edge-r2.as65100.example is now in strict drop-Invalid mode (no longer monitor-only), and RTR validators rpki-val1.as65100.example and rpki-val2.as65100.example use TCP port 8282 (moved from TCP port 3323).
```

---

## 4. Fresh-Session Memory Recall (`step4_memory_recall`)

- **Thread ID:** `as65100-recall-fresh` (brand-new `DeerFlowClient` instance and brand-new `InMemorySaver`, zero prior chat history)
- **Observed timing:** `48.86s` (`0` tool calls, warm KV cache)
- **Observed token usage:** `6,225` input / `75` output (`6,300` total)
- **Raw output:** `evidence/04_memory_recall.txt` (`215` chars)

```text
Do not call any tools or read any files. Based only on your persisted memory for AS 65100, what is the current RPKI ROV enforcement mode on edge-r1.as65100.example and edge-r2.as65100.example, and which TCP port do the RTR validators use? Answer in two short sentences.
```
