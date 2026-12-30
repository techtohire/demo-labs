# Demo Walkthrough — 567-labs/instructor Structured LLM Firewall Change Agent

## Opening CTA
Welcome everyone! Before we walk through this live GNS3 AI Network Automation lab showing how `567-labs/instructor` stops LLM firewall hallucinations with automatic validation retries, check out our hands-on networking and cloud security classes on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.

## Step-by-Step Live Demo Script
1. **4-Node AI NetOps Topology (`gns3/topology.png`):** Show `Instructor-NetOps-Agent` (`10.110.10.10`), `Edge-FRR-FW` (`:9000` control API + `iptables-nft`), `LLM-And-App-DMZ` (`:8000` OpenAI-compatible inference + `:8080` protected app), and `WAN-Client` (`198.51.100.20`).
2. **Pre-Change Isolation (`T1`):** Prove `WAN-Client` cannot reach `:9000` or `:8080` before the change.
3. **Live Hallucination Interception & Auto-Retry (`T2`):** Run `instructor_agent.py` — Attempt 1 returns dangerous `0.0.0.0/0`, Instructor's Pydantic `@validator` rejects it and feeds the error back to the LLM, Attempt 2 self-corrects to `198.51.100.20/32:8080`, and `Edge-FRR-FW` installs the rule!
4. **Live Data-Plane Proof (`T3`):** `WAN-Client` now reaches `http://172.16.110.20:8080/` cleanly!
5. **Hard Guardrail on Forbidden WAN SSH (`T4` & `T5`):** Ask the agent to open port `22` from WAN — Instructor exhausts retries and aborts, leaving `Edge-FRR-FW` with zero SSH exposure.
6. **Wire PCAP Proof (`T6`):** Inspect `captures/instructor-llm.pcap` showing both the rejected `0.0.0.0/0` attempt, the corrected `/32` retry, and live post-change `:8080` traffic.

## Closing CTA
Thanks for watching! Explore all of our hands-on AI networking, automation, and cloud security classes on Udemy at https://www.udemy.com/user/ccai/ and learn more at https://www.techtohire.com/about.
