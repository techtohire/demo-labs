-- ClickHouse High-Ingest Flow Telemetry Schema (NetFlow v9 / IPFIX / sFlow)
-- Partitioned daily, ZSTD-compressed, 30-day automatic TTL, sorted by (exporter_ip, dst_port, ts)
-- for sub-second top-talker, BGP peering, and DDoS volumetric queries across billions of rows.

CREATE DATABASE IF NOT EXISTS netflow;

CREATE TABLE IF NOT EXISTS netflow.flows_raw
(
    ts              DateTime64(3, 'UTC') CODEC(Delta, ZSTD(1)),
    flow_type       LowCardinality(String),
    exporter_ip     IPv4,
    sampling_rate   UInt32 DEFAULT 1,
    src_ip          IPv4,
    dst_ip          IPv4,
    proto           UInt8,
    src_port        UInt16,
    dst_port        UInt16,
    tcp_flags       UInt8,
    in_if           UInt32,
    out_if          UInt32,
    src_as          UInt32,
    dst_as          UInt32,
    bytes           UInt64 CODEC(T64, ZSTD(1)),
    packets         UInt64 CODEC(T64, ZSTD(1)),
    est_bytes       UInt64 MATERIALIZED bytes * greatest(sampling_rate, 1),
    est_packets     UInt64 MATERIALIZED packets * greatest(sampling_rate, 1)
)
ENGINE = MergeTree
PARTITION BY toYYYYMMDD(ts)
ORDER BY (exporter_ip, dst_port, src_ip, ts)
TTL toDateTime(ts) + INTERVAL 30 DAY DELETE
SETTINGS index_granularity = 8192;

-- Fast 1-minute rollup materialized view for Grafana Top-Talkers & DDoS dashboards
CREATE MATERIALIZED VIEW IF NOT EXISTS netflow.mv_top_talkers_1m
ENGINE = SummingMergeTree
PARTITION BY toYYYYMMDD(bucket)
ORDER BY (bucket, exporter_ip, dst_ip, dst_port, proto)
AS
SELECT
    toStartOfMinute(ts) AS bucket,
    exporter_ip,
    dst_ip,
    dst_port,
    proto,
    sum(bytes * greatest(sampling_rate, 1)) AS total_bytes,
    sum(packets * greatest(sampling_rate, 1)) AS total_packets,
    countIf(bitAnd(tcp_flags, 2) = 2 AND bitAnd(tcp_flags, 16) = 0) AS syn_only_flows
FROM netflow.flows_raw
GROUP BY bucket, exporter_ip, dst_ip, dst_port, proto;
