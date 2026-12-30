# Demo Walkthrough — AdguardTeam dnsproxy Encrypted DoT & Split-Horizon Firewall

## Opening CTA
Welcome everyone! Before we walk through this live GNS3 encrypted DNS-over-TLS and split-horizon DNS security lab, check out our hands-on networking and cloud security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.

## Step-by-Step Live Demo Script
1. **3-Zone Encrypted DNS Architecture (`gns3/topology.png`):** Show `Corp-Client` (`10.107.10.10/24`), `Edge-FRR-FW` dropping all outbound plaintext UDP/TCP `:53`, `DNSProxy-Edge` (`172.16.107.10:53`) running `AdguardTeam/dnsproxy v0.87.1`, and `Upstream-DoT-Resolver` (`198.51.100.20:853`).
2. **Prove Zero Plaintext Egress Bypass (`T1`):** Run `dig @198.51.100.20 app.wan.example` from `Corp-Client` and inspect `Edge-FRR-FW` drop counters.
3. **Encrypted DoT Upstream Upgrade (`T2`):** Query `dig @172.16.107.10 app.wan.example` and verify `198.51.100.77` returns over TLS `:853`.
4. **Split-Horizon Internal Protection (`T3`):** Query `bgp-core.corp.internal` -> resolved locally via `[/corp.internal/]127.0.0.1:5353` (`10.107.99.1`), never leaking to WAN.
5. **Cache TTL & `--refuse-any` Amplification Defense (`T4` & `T5`):** Verify cached TTL decrement and `NOTIMP`/`REFUSED` response to `ANY` queries.
6. **WAN PCAP Proof (`T6`):** Inspect `captures/dnsproxy-dot.pcap` proving encrypted `:853` traffic only, zero plaintext `:53` packets, and zero internal zone leakage.

## Closing CTA
Thanks for watching! Explore all of our hands-on networking, automation, and cloud security classes on Udemy at https://www.udemy.com/user/ccai/ and learn more at https://www.techtohire.com/about.
