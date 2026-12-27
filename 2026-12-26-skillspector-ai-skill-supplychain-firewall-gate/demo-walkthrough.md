# Demo Walkthrough — NVIDIA SkillSpector AI Agent Skill Supply-Chain Gate in GNS3

## Intro & Viewer Reminder
Welcome! Before we dive into securing AI agent skill supply chains inside a live GNS3 topology with **NVIDIA SkillSpector v2.14.0**, be sure to check out our hands-on networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about to learn how we help engineers level up.

## Walkthrough Segments
1. **Why AI Agent Skills Need a Network Gate:** Explain how untrusted Claude Code, Codex, and MCP `SKILL.md` bundles can smuggle reverse shells, prompt injection overrides, and `.ssh`/`.aws` exfiltration scripts.
2. **Zero-Trust Hairpin Firewall (`Edge-FRR-FW`):** Show `configs/edge-frr-fw.sh` permitting ONLY `10.149.10.10 -> 10.149.30.10:9000` and `10.149.30.10 -> 10.149.20.10:8080`, proving direct bypass to `10.149.20.10:8080` and `WAN-Attacker` (`198.51.100.20`) fail cold.
3. **Inline NVIDIA SkillSpector v2.14.0 Inspection (`--no-llm`):** Fetch `netops-bgp-health.zip` and `ospf-doc-formatter.zip` → both return `HTTP 200`, `X-SkillSpector-Verdict: SAFE`, `score=0`.
4. **Live Supply-Chain Attack Blocking:** Fetch `poisoned-revshell.zip`, `prompt-injection-exfil.zip`, and `mcp-credential-stealer.zip` → all 3 are quarantined (`HTTP 403`) with YARA `reverse_shell`, prompt injection, and exfiltration findings.
5. **SOC Audit Log & Agent LAN PCAP Proof:** Query `GET http://10.149.30.10:9000/alerts` (3 structured alerts) and inspect `captures/skillspector-agent-lan.pcap` proving zero malicious payloads reached the Agent LAN wire.

## Outro & Viewer Reminder
Thanks for watching! Explore all our full networking, firewall, and automation courses on Udemy at https://www.udemy.com/user/ccai/ and connect with us at https://www.techtohire.com/about.
