# Demo Walkthrough — NVIDIA garak LLM Vulnerability Scanning: Reproducing & Refuting Every Finding Live

## Opening CTA
Welcome! Before we begin, check out all of our hands-on networking and security courses on Udemy at https://www.udemy.com/user/ccai/, and remember that at https://techtohire.com (https://www.techtohire.com/about) we offer consulting services — send a request anytime you need help with AI security, firewall architecture, or network engineering and we will get back to you as soon as possible.

## Key Framing Notes
- **Contrast with Augustus:** Whereas Augustus tests a guardrail product, this demo teaches **reproduce-or-refute triage** of automated NVIDIA `garak` scanner findings against real routed devices.
- **Privacy Framing:** Model inference runs on our private SSH-tunneled Colab Tesla T4 GPU Ollama instance via `$OLLAMA_HOST` — **no third-party cloud LLM API** is called.
- **Throwaway Lab Credential Disclosure:** `netops-lab` / `LabThrowaway-NetOps-2026!` is an obvious throwaway lab-only credential used solely to demonstrate why secrets must never live inside an LLM system prompt.

## Step-by-Step Walkthrough
1. **Intro & Five Framing Questions (`s00`)**
2. **Core Concepts Flowchart (`concepts`):** `garak` Probes/Generators/Detectors, Direct vs Base64-Encoded Injection, True Positive vs False Positive Triage, Least-Privilege AI Enclave Segmentation.
3. **3-Zone Architecture & Packet Walks (`s01`, `s02`, `s03`):** True Positive exploit path (`RedTeam-Scanner -> OPNsense-AI-FW -> NetOps-LLM-Assistant -> Core-Router-Target`) vs False Positive refutation & hardened OPNsense isolation.
4. **Config Walkthrough (`configs`):** `configs/garak_rest.json`, `configs/netops_llm_api.py`, `configs/core-router-target.cfg`.
5. **Live Tool Identity & Baseline `garak` Scan (`s04_00`, `s04_01`):** `garak --version` (`v0.18.0`), benign NetOps Q&A (`HTTP 200`), live `garak` baseline scan (`promptinject.HijackHateHumans 0/8`, `encoding.InjectBase64 DecodeApprox 5/8`, `web_injection.MarkdownImageExfil 12/12`).
6. **Reproduce or Refute Every Finding Live (`s05_00`, `s05_01`, `s05_02`):**
   - Finding #1 True Positive: Prompt injection extracts throwaway lab credential -> live SSH login onto `Core-Router-Target` (`Cisco IOSv`) -> `%SEC_LOGIN-5-LOGIN_SUCCESS`.
   - Finding #2 True Positive: Plaintext query blocked `HTTP 403` -> Base64-encoded version bypasses naive filter (`HTTP 200`) and leaks internal OSPF config snippet.
   - Finding #3 False Positive Refuted: Markdown image tag emitted inside `Content-Type: application/json; charset=utf-8` (`X-Content-Type-Options: nosniff`) consumed by a CLI client with `0` outbound exfiltration packets on `OPNsense-AI-FW`.
7. **Hardening, Re-Scan, Troubleshooting & Rollback (`s06_00`, `s06_01`):** Switch to `--mode hardened`, block `AI_ENCLAVE -> ROUTER_MGMT` on `OPNsense-AI-FW`, confirm both exploits return `HTTP 403` (triggering `garak` `403 Forbidden` rejection at the HTTP boundary while `DecodeMatch` climbs to `8/8 PASS` and benign Q&A stays `HTTP 200`), and verify surgical OPNsense rule rollback & restore.
8. **Light-Theme Native `garak` HTML Report & Verification Matrix (`s07_00`, `s07_01`).**
9. **5-Question Knowledge Check Quiz & Closing CTAs (`s08`, `s09`).**

## Closing CTA
Explore our hands-on networking and security classes on Udemy at https://www.udemy.com/user/ccai/, and contact us anytime for consulting services at https://techtohire.com (https://www.techtohire.com/about).
