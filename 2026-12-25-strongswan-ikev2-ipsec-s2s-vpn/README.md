# strongSwan IKEv2 / IPsec Site-to-Site Encrypted Tunnel Lab (GNS3 Demo #49)

Build and verify a 100% air-gapped 5-node Site-to-Site IKEv2/IPsec VPN lab in GNS3 using **[strongswan/strongswan](https://github.com/strongswan/strongswan)** (3,097★ on GitHub).

## Learning Objectives
- Establish an **IKEv2 + AES-256-GCM IPsec ESP tunnel** across an untrusted ISP transit router (`ISP-WAN-Router`) that holds **zero routes** to either private corporate LAN (`10.49.10.0/24` or `10.49.20.0/24`).
- Inspect live strongSwan `swanctl --list-sas` and Linux kernel `ip xfrm state` counters as encrypted ICMP and confidential HTTP traffic (`TOP_SECRET_CORP_PAYLOAD_49`) traverse the tunnel.
- Prove fail-closed encrypted isolation: terminating the IPsec SA immediately severs Site A → Site B reachability with zero cleartext fallback, and re-initiating restores `200 OK`.
- Verify on `ISP-WAN-Router eth0` wire PCAP (`captures/ipsec-isp-wan.pcap`) that **ONLY IKEv2 (`UDP/500`) and ESP (`proto 50`)** cross the ISP with **0 plaintext payload leaks**.

## Topology & IP Plan

![Topology](gns3/topology.png)

| Node | Template | Interfaces | Role |
|---|---|---|---|
| `SiteA-Host` | `FRR - LabForge` | `eth0: 10.49.10.10/24` | Site A corporate client |
| `SiteA-VPN-GW` | `FRR - LabForge` | `eth0: 10.49.10.1/24`, `eth1: 198.51.100.2/30` | strongSwan IKEv2/IPsec gateway (`sitea.corp.lab`) |
| `ISP-WAN-Router` | `FRR - LabForge` | `eth0: 198.51.100.1/30`, `eth1: 203.0.113.1/30` | Untrusted ISP transit (0 private routes) + PCAP wiretap |
| `SiteB-VPN-GW` | `FRR - LabForge` | `eth0: 10.49.20.1/24`, `eth1: 203.0.113.2/30` | strongSwan IKEv2/IPsec gateway (`siteb.corp.lab`) |
| `SiteB-Host` | `FRR - LabForge` | `eth0: 10.49.20.10/24` | Confidential Site B HTTP app (`:8080`) |

## Two Replication Paths
- **Option A:** Import `gns3/strongswan-ikev2-ipsec-s2s-vpn.gns3project` in GNS3, then run `python3 scripts/setup_lab.py && python3 scripts/verify.py`.
- **Option B:** Run `python3 scripts/build_gns3_lab.py && python3 scripts/setup_lab.py && python3 scripts/verify.py`.

## Cleanup
Stop all nodes and close project `ag-demo-strongswan-ikev2-ipsec-s2s-vpn` in GNS3 when finished.
