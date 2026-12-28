# Demo Walkthrough: NTC-Templates v9.4.1 TextFSM Structured CLI Router Audit

## Intro & Course Resources
Welcome to this hands-on GNS3 network automation walkthrough! Before we convert raw multi-vendor CLI tables into structured JSON compliance checks using Network to Code's NTC-Templates, check out our Udemy courses at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for engineering guides and career resources.

## 1. Architecture & TextFSM Structured Parsing
- Walk through `gns3/topology.png`: `NetAuto-Parser` (`10.76.10.10`), `Mgmt-FRR-FW` (blocks `Corp-User` `:22`), `Core-Router` (`172.16.76.10:22`), and `Corp-User` (`10.76.30.10`).
- Inspect `configs/parse_and_audit.py` calling `parse_output()` for `linux / ip route show`, `cisco_ios / show ip interface brief`, and `cisco_ios / show ip bgp summary`.

## 2. Live Provisioning & 6-Test Structured Drift Verification
```bash
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```
- Show all 6 passing tests: `Corp-User` SSH dropped, baseline structured parsing (`0` drift), injected `GigabitEthernet0/1` down + `10.200.76.3` BGP `Idle` caught cleanly, recovery verified (`42` BGP prefixes), strict `RejectPolicy` host-key check, and encrypted TCP/22 PCAP (`cleartext_leak=False`).

## Outro & Next Steps
You now have a complete, repeatable GNS3 blueprint for replacing fragile CLI regexes with NTC-Templates TextFSM structured telemetry. Check out our Udemy courses at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for more hands-on labs.
