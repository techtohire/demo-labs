# Practice Scripts — IPsec IKEv2 Route-Based VPN & BGP over VTI

Runnable Linux strongSwan, FRRouting, XFRM interface, and diagnostic scripts matching the **Network Technician** deep-dive video.

## Contents
- `strongswan/swanctl.conf`: Dual-tunnel IKEv2 (`AES-256-GCM-16`, DH Group 20/ECP384, DPD 10s/30s, `replay_window = 1024`, wildcard `0.0.0.0/0` selectors bound to `if_id` 10 & 20).
- `frr/frr.conf`: eBGP `AS 65100 <-> AS 65200` over `xfrm0` & `xfrm1` with BFD (`300ms x 3`), `maximum-paths 2` ECMP, Local-Preference, and AS-Path Prepending route-maps.
- `linux/setup-xfrm-vti.sh`: Creates `xfrm0`/`xfrm1` (`MTU 1400`), disables `rp_filter`, and clamps TCP MSS to `1350` bytes.
- `verify-ipsec-bgp.sh`: 4-layer troubleshooting script (`swanctl --list-sas`, `/proc/net/xfrm_stat`, `vtysh` BGP/BFD, and `1400B` DF-bit ping test).

## Learn More
- Udemy Classes: https://www.udemy.com/user/ccai/
- Hands-On Architecture Help: https://www.techtohire.com/about
