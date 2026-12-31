# Demo Walkthrough: Ollama GPU Syslog Triage & Live Multi-Vendor Device Verification Lab

> **Opening CTA:** Check out hands-on networking, security, and automation courses on Udemy at https://www.udemy.com/user/ccai/, and visit https://www.techtohire.com/about if you need consulting help.

1. **Intro & 5-Question Framing:** Honest framing — inference runs on our private SSH-tunneled Colab GPU Ollama endpoint via `$OLLAMA_HOST` (**no third-party cloud LLM API**, never claiming "air-gapped"), and every LLM diagnosis is checked against live Cisco/Arista device state!
2. **Core Concepts Flowchart:** Multi-vendor syslog formats (UDP `:514`), deduplication, self-hosted Ollama structured JSON prompting (`format: "json"`), LLM hallucination risk in NetOps, and deterministic ground-truth CLI verification (`VERIFIED` vs `REFUTED`).
3. **Architecture & 1-Hop-at-a-Time Packet Walks:** Walk #1 (Dual Faults -> UDP `:514` -> Ollama JSON Grouping) and Walk #2 (Closed-Loop Read-Only Live CLI Verification & Refutation Guard).
4. **Config & Code Walkthrough:** Cisco/Arista `logging host 10.195.10.10`, `scripts/triage_and_verify.py` prompt/dedup/verifier, and `configs/cisco-branch-3.cfg` static management route so syslogs survive a BGP outage.
5. **Live Baseline (`s04_00`):** Ollama model ready, OSPF `FULL`, BGP `Established`, `100%` pings to `10.195.2.2` and `10.195.3.3`.
6. **Live Dual-Fault Injection, Ollama Triage & Refuted-Claim Proof (`s05_00..02`):** Inject Arista `mtu 1400` (`OSPF EXSTART`) + Branch `remote-as 65999` (`BGP bad peer AS`) + noisy loopback flaps -> capture real UDP `:514` syslogs -> run `triage_and_verify.py --inject-refuted-test` -> inspect both `VERIFIED` proofs AND the mandatory `REFUTED BY LIVE DEVICE STATE` safety check!
7. **Live Remediation & Pipeline Troubleshooting (`s06_00..01`):** Fix Arista MTU `1500` & Branch AS `65401`, prove `FULL`/`Established`/`100%` ping recovery, and troubleshoot syslog delivery (`show logging`, `ss -ulnp | grep :514`, dedup compression).
8. **Light-Theme Triage-vs-Truth Portal (`s07_00..01`) + 5-Question Quiz + Closing CTAs.**

> **Closing CTA:** Check out Udemy classes at https://www.udemy.com/user/ccai/ and submit a consulting request at https://techtohire.com / https://www.techtohire.com/about.
