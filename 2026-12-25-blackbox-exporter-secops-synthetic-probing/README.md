# Prometheus Blackbox Exporter Multi-Protocol SecOps Synthetic Probing Lab (GNS3)

- **Category:** Security Operations (SecOps)
- **Upstream GitHub Project:** [prometheus/blackbox_exporter](https://github.com/prometheus/blackbox_exporter) (**6,015★** at discovery, Go, `v0.30.0`)
- **GNS3 Project Name:** `ag-demo-blackbox-exporter-secops-synthetic-probing`
- **Verification Status:** Automated 6/6 live air-gapped verification (`captures/verify-output.txt`)

## Overview & Learning Objectives

[Prometheus Blackbox Exporter](https://github.com/prometheus/blackbox_exporter) performs active external synthetic probing across HTTP, HTTPS, TCP, DNS, and ICMP, exposing structured Prometheus metrics (`probe_success`, `probe_http_status_code`, `probe_failed_due_to_regex`, `probe_duration_seconds`) that pinpoint **exact failure layers** during SecOps incidents.

In this hands-on air-gapped 3-zone GNS3 SecOps lab, you will build and verify:
1. Strict perimeter isolation (`Edge-FRR-FW` blocks unauthorized DMZ -> SOC `:9115` scrapes while permitting authorized SOC synthetic probes across HTTP `:8080`, TCP `:8443`, and ICMP).
2. Healthy multi-protocol baseline (`probe_success = 1` across `http_2xx_health`, `tcp_banner_check`, and `icmp_reachability` for both `DMZ-API` and `Core-DB`).
3. **L7 Outage Isolation (`HTTP 503`):** Inject an HTTP `503` outage on `DMZ-API` and watch Blackbox Exporter flag `probe_success 0` (`probe_http_status_code 503`) while TCP `:8443` stays `1` — proving an application fault rather than a network outage.
4. **Silent HTTP 200 Web Defacement Detection:** Tamper `DMZ-API`'s response body while still returning HTTP `200 OK` — Blackbox Exporter's `fail_if_body_not_matches_regexp` immediately catches the attack (`probe_success 0`, `probe_failed_due_to_regex 1`)!
5. **L4 Firewall Block Isolation & Full Recovery:** Block TCP `:8443` at `Edge-FRR-FW` (`tcp_banner_check -> 0`, `icmp_reachability -> 1`), then restore normal state (`probe_success -> 1` across all modules).
6. Wire PCAP forensics (`captures/blackbox-probes.pcap`) capturing real routed HTTP `:8080`, TCP `:8443`, and ICMP synthetic probe packets.

## Network Topology

![Blackbox Exporter SecOps Synthetic Probing Topology](gns3/topology.png)

## Replication Paths

### Option A — Import Portable GNS3 Project
1. GNS3 -> **File -> Import portable project** -> `gns3/blackbox-exporter-secops-synthetic-probing.gns3project`
2. Run `python3 scripts/setup_lab.py && python3 scripts/verify.py`

### Option B — Build from Scratch via GNS3 REST API
```bash
export GNS3_SERVER=http://127.0.0.1:3080
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```

## Cleanup
Stop all nodes and close `ag-demo-blackbox-exporter-secops-synthetic-probing` in GNS3 when done.
