CREATE TABLE IF NOT EXISTS acct_bgp (
    as_src INT(8) NOT NULL DEFAULT 0,
    as_dst INT(8) NOT NULL DEFAULT 0,
    as_path CHAR(64) NOT NULL DEFAULT '',
    comms CHAR(64) NOT NULL DEFAULT '',
    local_pref INT(8) NOT NULL DEFAULT 0,
    med INT(8) NOT NULL DEFAULT 0,
    peer_ip_src CHAR(45) NOT NULL DEFAULT '0.0.0.0',
    net_src CHAR(45) NOT NULL DEFAULT '0.0.0.0',
    net_dst CHAR(45) NOT NULL DEFAULT '0.0.0.0',
    mask_src INT(2) NOT NULL DEFAULT 0,
    mask_dst INT(2) NOT NULL DEFAULT 0,
    packets INT NOT NULL DEFAULT 0,
    bytes BIGINT NOT NULL DEFAULT 0,
    stamp_inserted DATETIME NOT NULL DEFAULT '0000-00-00 00:00:00',
    stamp_updated DATETIME,
    PRIMARY KEY (as_src, as_dst, as_path, comms, local_pref, med, peer_ip_src, net_src, net_dst, mask_src, mask_dst, stamp_inserted)
);

DROP VIEW IF EXISTS v_bgp_flows;
CREATE VIEW v_bgp_flows AS
SELECT
    as_src,
    as_dst,
    TRIM(as_path) AS as_path,
    TRIM(comms) AS comms,
    local_pref,
    med,
    peer_ip_src,
    CASE WHEN mask_src > 0 THEN net_src || '/' || mask_src ELSE net_src END AS net_src,
    CASE WHEN mask_dst > 0 THEN net_dst || '/' || mask_dst ELSE net_dst END AS net_dst,
    mask_src,
    mask_dst,
    packets,
    bytes,
    stamp_inserted,
    stamp_updated
FROM acct_bgp
WHERE as_dst > 0 AND mask_dst > 0;
