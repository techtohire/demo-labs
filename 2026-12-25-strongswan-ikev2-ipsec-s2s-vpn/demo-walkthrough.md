# Demo Walkthrough — strongSwan IKEv2 / IPsec Site-to-Site Encrypted Tunnel Lab

## Opening & CTA
Welcome to Network Technician! Before we build and verify a live 5-node strongSwan IKEv2/IPsec Site-to-Site VPN tunnel in GNS3 with real kernel XFRM encryption and ISP wiretap PCAP proof, check out our structured networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for engineering guides and resources.

## Step-by-Step Live Walkthrough
1. **Topology & Blind ISP Transit:** Review `gns3/topology.png` highlighting how `ISP-WAN-Router` has zero routes to `10.49.10.0/24` or `10.49.20.0/24`.
2. **swanctl Configs:** Walk through `configs/sitea-swanctl.conf` and `configs/siteb-swanctl.conf` (IKEv2, `aes256gcm16-prfsha256-modp2048`, `mode = tunnel`).
3. **Build & Provision:** Run `python3 scripts/build_gns3_lab.py` and `python3 scripts/setup_lab.py`.
4. **Live Verification (`6/6 PASS`):** Run `python3 scripts/verify.py`:
   - IKEv2 SA `ESTABLISHED` & `AES_GCM_16_256` ESP Tunnel SA `INSTALLED` in kernel XFRM
   - Encrypted Site A → Site B ping (0% loss) & confidential HTTP payload delivery
   - `swanctl --list-sas` `bytes_i` & `bytes_o` increment live
   - Fail-closed SA teardown immediately isolates Site B; re-initiation restores `200 OK`
   - ISP wire PCAP (`captures/ipsec-isp-wan.pcap`) proves live IKEv2 + ESP packets and **0 plaintext leaks**.

## Closing & CTA
Thank you for watching! Replicate this lab locally using `gns3/strongswan-ikev2-ipsec-s2s-vpn.gns3project` or `scripts/build_gns3_lab.py`. Explore our Udemy courses at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about!
