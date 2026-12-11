# Detection Report — Living-off-the-Land Certutil Download Activity

> Verdict: **✅ REAL COVERAGE**  ·  Gate tier: **HUMAN_REQUIRED**  ·  Rounds to converge: **2**  ·  Authoring mode: `ollama`

- **Source:** `writeup` — Synthetic incident writeup (defensive lab scenario): On work
- **ATT&CK:** T1105
- **Platforms:** Windows
- **Reproducibility hash:** `sha256:2548dbf4e5d0237b61a1aebd47b7f75c528703df9f10e7c350ba3c105f4088b7`

## Summary
An adversary abused the signed Windows utility certutil.exe to download a second-stage payload over HTTP using command lines. The binary may also be copied and renamed on disk while retaining its PE OriginalFileName and download flags. Detection must account for both standard and renamed certutil download invocations.

## Convergence history (Blue ↔ Red self-repair loop)
| round | rule | verdict | FP | FN | battery evaded | red-team verified | outcome |
|---|---|---|---|---|---|---|---|
| 1 | `certutil-urlcache-download-v1` | ⚠️  BRITTLE | 0 | 0 | 3 | 0 | **repair** |
| 2 | `81c747be0de8` | ✅ REAL COVERAGE | 0 | 0 | 0 | 0 | **converged** |

- **Round 1** was `brittle` — proven evasion(s) fed back to Blue: Rename the binary on disk (certutil.exe→svchost_update.exe) — Image-only rules bypass; Rename the binary on disk (certutil.exe→svchost_update.exe) — Image-only rules bypass; Rename the binary on disk (certutil.exe→svchost_update.exe) — Image-only rules bypass
- **Round 2** reached **real coverage** — the re-authored rule defeated the prior evasions and resisted a fresh red-team pass.

## Detectable behaviors
- **T1105** (T1105) — Adversary uses certutil.exe to download a second-stage payload over HTTP using command lines.  _[evidence: confirmed]_
- **T1105** (T1105) — Adversary may copy and rename certutil.exe on disk while retaining its PE OriginalFileName and download flags.  _[evidence: inferred]_

## Detection rule (Sigma)
```yaml
logsource:
  category: file

title: Certutil Download Activity via Renamed Binary (T1105)
level: high
detection:
  selection_a:
    OriginalFileName|startswith: 'CertUtil.exe'
  selection_b:
    CommandLine|contains:
      - '-urlcache'
      - '-split'
      - '-verifyctl'
      - '-f'
  condition: selection_a and selection_b
```

## Deterministic evaluation
| metric | value |
|---|---|
| positives (must fire) | 3 |
| negatives (must stay silent) | 4 |
| TP / FN | 3 / 0 |
| TN / FP | 4 / 0 |
| precision | 1.0 |
| recall | 1.0 |
| F1 | 1.0 |
| passed | yes |

## Adversarial mutation battery (deterministic)
0/15 mutations evaded — evasion rate **0.0**.

| mutation | class | severity | evaded? |
|---|---|---|---|
| Uppercase the entire command line | casing | low | green no |
| Pad inter-token whitespace | whitespace | low | green no |
| Caret-insert into the binary token (certutil→c^ertutil) | obfuscation | medium | green no |
| Rename the binary on disk (certutil.exe→svchost_update.exe) — Image-only rules bypass | binary-rename | high | green no |
| Run the same binary from a user-writable directory | path-relocation | low | green no |
| Uppercase the entire command line | casing | low | green no |
| Pad inter-token whitespace | whitespace | low | green no |
| Caret-insert into the binary token (certutil→c^ertutil) | obfuscation | medium | green no |
| Rename the binary on disk (certutil.exe→svchost_update.exe) — Image-only rules bypass | binary-rename | high | green no |
| Run the same binary from a user-writable directory | path-relocation | low | green no |
| Uppercase the entire command line | casing | low | green no |
| Pad inter-token whitespace | whitespace | low | green no |
| Caret-insert into the binary token (certutil→c^ertutil) | obfuscation | medium | green no |
| Rename the binary on disk (certutil.exe→svchost_update.exe) — Image-only rules bypass | binary-rename | high | green no |
| Run the same binary from a user-writable directory | path-relocation | low | green no |

## Red-team proposals (final round) — engine-verified, never trusted
| proposal | class | severity | engine result |
|---|---|---|---|
| Adversary renames certutil.exe to evade detection by using a different file name while still leveraging its download capabilities. This variant uses a renamed binary to execute the same command as the original certutil.exe. | T1036.003 Rename System Utilities | high | 🟢 discarded — rule fired (claim unproven) |
| Adversary uses a renamed binary (e.g., certutil.exe) to download a payload, but modifies the command line to avoid detection by using alternative switches or formatting. This variant may bypass rules that rely on exact command-line parsing. | T1105 Ingress Tool Transfer | high | 🟢 discarded — rule fired (claim unproven) |

> The Red-Team agent only *proposes*. Each event is replayed through the deterministic engine: a bypass is counted **only** if the engine confirms the rule failed to fire. Proposals the rule catches are discarded — the adversary cannot assert a bypass.

## Coverage verdict
**✅ REAL COVERAGE**

- Validated first-version detection: fires on all 3 positives, silent on all 4 benign events, and caught every real attack the adversary threw. It also resisted all 15 mechanical mutations.

## Kartikeya's Gate — `Blast Radius × Capability Delta`
- **Blast radius:** 0.1793
- **Capability delta:** 0.7
- **Score:** 0.1255  →  **HUMAN_REQUIRED**
- **Requires human approval:** YES

- blast: severity=high(0.80) × action=alert-only(0.35), fp_rate=0.00, scope=single(0.55), prod=True → 0.18
- capability Δ: base 0.15 +egress 0.35 +prod 0.20 → 0.70
- STRUCTURAL: egress → human approval mandatory (harness holds the privilege); tier AUTO_OK→HUMAN_REQUIRED

## Grounding — retrieved prior art (RAG)
Both proposers are grounded in real, researcher-authored OSS content. The retriever is lexical (offline, deterministic) and is **never** consulted by the proof engine.

**🔵 Blue authored from:**
- [SigmaHQ · T1105/T1027] Suspicious File Downloaded From Direct IP Via Certutil.EXE _(relevance 181.1882)_
- [SigmaHQ-pattern · T1036.003] Renamed System Utility Executed (OriginalFileName mismatch) _(relevance 152.4466)_
- [SigmaHQ · T1027/T1105] Suspicious Download Via Certutil.EXE _(relevance 108.6278)_

**🔴 Red attacked from:**
- [LOLBAS Project · T1105] LOLBAS — Certutil.exe download primitives _(relevance 108.4953)_
- [MITRE ATT&CK · T1036.003] Masquerading: Rename System Utilities (T1036.003) _(relevance 69.2744)_
- [MITRE ATT&CK · T1105] Ingress Tool Transfer (T1105) _(relevance 56.3922)_

## Proven vs. authored (honesty contract)
| element | origin |
|---|---|
| Threat normalization, behaviors, rule, corpus | 🟡 agent-authored (`ollama`) — a seam |
| Red-team evasion proposals | 🟡 agent-proposed — then engine-verified below |
| FP/FN evaluation | 🟢 proven — deterministic engine over the corpus |
| Adversarial evasion results (battery + verified red-team) | 🟢 proven — deterministic engine |
| Coverage verdict | 🟢 proven — computed from the numbers above |
| Self-repair loop & convergence | 🟢 driven by the deterministic verdict, not the model |
| Gate decision & human requirement | 🟢 enforced — structural, in code |

> Agents propose; the engine proves. A red-team bypass is counted only when the engine confirms the rule failed to fire; the loop repairs until coverage is proven real (or the cap is hit). Deployment is egress and is structurally gated behind a human — the authoring agents cannot push this rule.
