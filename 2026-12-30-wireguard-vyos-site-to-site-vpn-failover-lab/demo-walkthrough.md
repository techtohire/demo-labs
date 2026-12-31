# Demo Walkthrough — WireGuard Dual-WAN Site-to-Site VPN Failover on VyOS 1.5 with OSPF & BFD

## Opening CTA
Welcome! Before we dive in, check out our hands-on networking and security courses on Udemy at https://www.udemy.com/user/ccai/, and remember that at https://techtohire.com (https://www.techtohire.com/about) we offer consulting services — send a request anytime you need architecture, VPN, or failover help and we will get back to you as soon as possible.

## Chapter Flow & Live Commands

1. **Intro & Five Framing Questions:** Explain why WireGuard's stateless UDP design cannot detect a silent upstream ISP outage on its own, and how combining two VyOS 1.5 WireGuard tunnels (`wg0` over Cisco IOSv `ISP-Primary` and `wg1` over Arista cEOS `ISP-Backup`) with OSPF point-to-point and BFD (`300 ms × 3`) delivers sub-second/one-second failover.
2. **Core Concepts Flowchart:** Curve25519 + ChaCha20-Poly1305 cryptokey routing, why `allowed-ips 0.0.0.0/0` is required for OSPF multicast (`224.0.0.5`) and remote LAN prefixes, why pinned `/32` underlay static routes prevent recursive tunnel collapse, OSPF point-to-point cost asymmetry (`10` vs `100`), and BFD inside encrypted tunnels (`900 ms` detect vs `40 s` OSPF Dead).
3. **Architecture & 1-Hop-at-a-Time Packet Walks:**
   - Normal encrypted flow (`Branch-Host -> VyOS-Branch -> wg0 UDP :51820 -> ISP-Primary -> VyOS-HQ -> HQ-Host`).
   - Silent ISP-Primary cut (`Gi0/0 shutdown`), BFD timeout, OSPF shift to `wg1` (`UDP :51821` over Arista `ISP-Backup`), and clean automatic failback.
4. **Config Walkthrough:** Review `configs/vyos-hq-wireguard.txt`, `configs/vyos-branch-wireguard.txt`, and `configs/isp-routers.txt`.
5. **Live Lab Baseline & Tunnel Build (`s04_00`, `s04_01`):**
   - Verify `VyOS 2026.11.17-0016-rolling`, dual-ISP underlay reachability, and pre-VPN LAN isolation (`100% loss`).
   - Generate Curve25519 keys (`generate pki wireguard key-pair`), bring up `wg0` and `wg1`, verify both BFD peers `up`, both OSPF adjacencies `Full/-`, and `10.70.10.0/24` installed via `wg0` (`metric 11`).
6. **Live Primary Proof & Silent ISP-Primary Cut Failover (`s05_00`, `s05_01`):**
   - Ping `HQ-Host` (`0% loss`, `2.35 ms` avg), verify `wg0` transfer bytes and encrypted `UDP :51820` via `tcpdump -i eth3 udp port 51820`.
   - Shut `GigabitEthernet0/0` on Cisco `ISP-Primary` during live 5 Hz ping stream -> measure **`1,030.2 ms` outage (`4 lost pings`, gap `seq 20 -> 25`)**, confirm `wg0` BFD `down`, `10.70.10.0/24` shifted to `wg1` (`metric 101`), encrypted `UDP :51821` on `eth4`, and climbing `wg1` transfer counters.
7. **Live Troubleshooting & Automatic Failback (`s06_00`, `s06_01`):**
   - Inspect `show ip ospf interface wg0` (`MTU 1420`, `POINTTOPOINT`, `Cost 10`, `BFD 300/300 × 3`) and `allowed-ips 0.0.0.0/0` + pinned `/32` underlay static routes.
   - Restore Cisco `ISP-Primary Gi0/0` (`no shutdown`) during live 5 Hz ping stream -> measure **`0.0 ms` (`0 lost pings`, `45/45` received)** hitless failback back to `wg0` (`metric 11`).
8. **Light-Theme Failover & Encryption Audit Portal (`s07_00`, `s07_01`):** Compare 3-phase `wg0`/`wg1` counters and wire captures (`UDP :51820` vs `UDP :51821`).
9. **5-Question Knowledge Check Quiz & Closing CTAs.**

## Closing CTA
Check out our full hands-on courses on Udemy at https://www.udemy.com/user/ccai/, and reach out anytime for network architecture and VPN resilience consulting at https://techtohire.com (https://www.techtohire.com/about).
