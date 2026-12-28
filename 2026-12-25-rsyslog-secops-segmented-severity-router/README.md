# Rsyslog 8.2204.1 SecOps Multi-Severity Log Router & Anti-Spoof Shield Lab (GNS3)

- **Featured GitHub Project:** [rsyslog/rsyslog](https://github.com/rsyslog/rsyslog) (**2,361★**, high-performance rocket-fast syslog ingestion & RainerScript ETL engine, `8.2204.1`)
- **Category:** Security Operations (SecOps)
- **GNS3 Project:** `ag-demo-rsyslog-secops-segmented-severity-router`

## Overview & Learning Objectives

Enterprise SOC pipelines rely on deterministic syslog routing to separate critical intrusion alerts from routine operational telemetry without dropping packets or accepting forged external events. In this 3-zone air-gapped GNS3 lab, you will:

1. Enforce an anti-spoof TCP/514 firewall on `Edge-FRR-FW` (`iptables-nft FORWARD DROP`), blocking `WAN-Spoofer` (`10.74.30.10`) from injecting forged syslog messages while permitting strictly `Prod-App` (`10.74.10.10`).
2. Configure **Rsyslog `8.2204.1`** with `imtcp` (`:514`), a custom RFC 3339 `SecOpsLine` template (`host=%FROMHOST-IP%`), and RainerScript severity/facility routing (`critical.log`, `audit.log`, `all.log`).
3. Verify critical/error alerts (`<= 3`) isolate cleanly into `critical.log`, `authpriv`/`local0` events route into `audit.log`, and `0` forged WAN entries ever reach disk.
4. Capture real TCP/514 wire traffic on `Edge-FRR-FW:eth1` into `captures/rsyslog-secops-tcp514.pcap`.

## Topology

![Rsyslog SecOps Multi-Severity Router Topology](gns3/topology.png)

## Replication Paths

### Option A: Import Portable GNS3 Project
1. **File -> Import portable project** -> `gns3/rsyslog-secops-segmented-severity-router.gns3project`.
2. Start nodes and run `python3 scripts/setup_lab.py`.

### Option B: Build from Scratch via REST API
```bash
export GNS3_SERVER="http://127.0.0.1:3080"
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```

## Cleanup

Stop all nodes and close the GNS3 project after verification.
