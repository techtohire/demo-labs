# OpenVPN TLS-Crypt & AES-256-GCM Site-to-Site Routed VPN Across Blind ISP Lab

- **Featured Open-Source Project:** [OpenVPN/openvpn](https://github.com/OpenVPN/openvpn) (**15,033 stars**)
- **Category:** Network Security
- **Lab Architecture:** 5-node air-gapped GNS3 transit topology (`HQ-App-Host` → `HQ-OpenVPN-GW` → `ISP-WAN-Router` → `Branch-OpenVPN-GW` → `Branch-Client`)

## Overview & Learning Objectives

[OpenVPN](https://github.com/OpenVPN/openvpn) (15,033+ stars on GitHub) is one of the world's most widely deployed open-source TLS VPN engines. When hardened with mutual X.509 PKI, `--remote-cert-tls server`, `--tls-crypt` (which both authenticates AND encrypts every control-channel packet so passive ISP observers cannot even inspect certificate metadata), and `--data-ciphers AES-256-GCM`, OpenVPN securely bridges private RFC 1918 site networks across completely untrusted public ISPs.

In this hands-on GNS3 lab you will:
1. Build a 5-node transit topology where `ISP-WAN-Router` holds **zero private `10.55.0.0/16` routes** (only public RFC 5737 transit links `198.51.100.0/24` and `203.0.113.0/24`).
2. Provision a full lab X.509 PKI + `tls-crypt` pre-shared key and establish an encrypted `AES-256-GCM` `tun0` tunnel with `ccd/branch-gw` (`iroute 10.55.20.0 255.255.255.0`).
3. Verify end-to-end encrypted `Branch-Client → HQ-App-Host` ping (`0%` loss) and confidential HTTP API delivery (`SECRET_OPENVPN_PAYLOAD_54`).
4. Prove fail-closed security on tunnel teardown (`ISOLATED`) and seamless reconnect (`HTTP 200`), and verify in `captures/isp-openvpn.pcap` that the blind ISP wire sees strictly encrypted UDP `1194` frames with **zero cleartext payload leaks**.

## Topology Diagram

![OpenVPN TLS-Crypt Site-to-Site Routed VPN Topology](gns3/topology.png)

## Replication Paths

### Option A — Import Portable GNS3 Project
Import `gns3/openvpn-tlscrypt-s2s-routed-tunnel.gns3project` in GNS3, then run:
```bash
python3 scripts/setup_lab.py
python3 scripts/verify.py
```

### Option B — Build From Scratch via GNS3 REST API
```bash
export GNS3_SERVER="http://127.0.0.1:3080"
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py | tee captures/verify-output.txt
```

## Cleanup
Stop all nodes and close `ag-demo-openvpn-tlscrypt-s2s-routed-tunnel` in GNS3 when finished.
