# gNMI Protocol Internals, OpenConfig YANG & `gnmic` Config/Telemetry Lab

Runnable `gnmic` YAML, Arista EOS / Cisco IOS XR gNMI TLS configs, and a self-tested Python gNMI PathElem / SetRequest / Subscribe simulator from the **Network Technician** gNMI Protocol Deep Dive.

## Contents
- `router/arista-eos-gnmi.cfg` — Arista EOS `management api gnmi` config (`TCP/6030`, TLS 1.3).
- `router/cisco-iosxr-gnmi.cfg` — Cisco IOS XR `grpc` server config (`TCP/57400`, mutual TLS, stream limits).
- `gnmic/gnmic-subscribe.yaml` — Dual `STREAM ON_CHANGE` (interface & BGP state) + `10s SAMPLE` counters using `json_ietf`.
- `pygnmi/gnmi_config_and_sub.py` — Validates configs, parses OpenConfig XPaths into `gnmi.proto` `PathElem` structures, builds an atomic `SetRequest`, and simulates `sync_response` + live BGP `ON_CHANGE` push (`--self-test`).
- `triage-gnmi.sh` — Runs the offline verifier and prints the 4-layer `gnmic` CLI playbook (`capabilities`, `get`, `set`, `subscribe`).

## Quick Local Practice
```bash
chmod +x triage-gnmi.sh
./triage-gnmi.sh
```
