# Practice Scripts — NetFlow v9, IPFIX & sFlow Telemetry Pipeline (GoFlow2 + ClickHouse + Grafana)

This folder contains runnable router exporter templates, a GoFlow2 + ClickHouse reference stack, ClickHouse MergeTree DDL with materialized views, and a self-tested Python flow anomaly detector.

## Files

- `routers/iosxe-flexible-netflow.cfg`: Cisco IOS XE IPFIX (UDP/4739) configuration with 60s active timeout, BGP ASN fields, and 1-in-1000 random sampling.
- `routers/arista-sflow.cfg`: Arista EOS wire-speed hardware ASIC sFlow v5 (UDP/6343) configuration with 1-in-4096 sampling.
- `goflow2/docker-compose.yml`: Reference collector listening on UDP 2055 (NetFlow v9), 4739 (IPFIX), and 6343 (sFlow) + ClickHouse server.
- `clickhouse/flows_schema.sql`: Partitioned, ZSTD-compressed `MergeTree` schema + 1-minute `SummingMergeTree` materialized view tracking sampling-adjusted bytes/packets and SYN-only flood counts.
- `analyze_flows.py`: Offline Python analyzer verifying `sampling_rate` scaling and flagging SYN floods and high-egress exfiltration (`python3 analyze_flows.py --self-test`).
