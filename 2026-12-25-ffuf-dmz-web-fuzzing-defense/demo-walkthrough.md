# Demo Walkthrough — ffuf v2.3.0 DMZ Web Fuzzing & nftables Defense

## Opening CTA
Welcome to Network Technician! Before we fuzz a routed DMZ web application with ffuf v2.3.0 and lock it down with blue-team remediation plus nftables rate limiting, check out our hands-on courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for additional guides and career resources.

## Walkthrough Highlights
1. Show 3-node routed topology (`gns3/topology.png`): `RedTeam-Fuzzer` (`198.51.100.10`) → `Edge-FW` (`nftables`) → `DMZ-WebApp` (`172.16.190.10:8080`).
2. Run pre-hardening `ffuf` directory scan (`wordlist-paths.txt`) exposing `/admin`, `/backup.sql`, `/.env`, `/metrics`, and `/api/v1/debug`.
3. Run `ffuf` header fuzzing (`-H 'X-API-Key: FUZZ'`) discovering `dev-debug-token-2026`.
4. Apply blue-team hardening + `nftables` `fuzz_guard` on `Edge-FW` and re-audit proving 0 leaks, active `nftables` burst drops, `/health` 200 OK, and wire PCAP capture.

## Closing CTA
Replicate this complete Red/Blue lab via `gns3/ffuf-dmz-web-fuzzing-defense.gns3project` or `scripts/build_gns3_lab.py`. Explore our Udemy courses at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about!
