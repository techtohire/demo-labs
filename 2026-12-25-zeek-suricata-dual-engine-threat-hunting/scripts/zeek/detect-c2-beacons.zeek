# Zeek Policy Script: Enrich SSL/TLS logs & raise Notice on direct-IP TLS (no SNI)
# Usage: zeek -C -r sample.pcap scripts/zeek/detect-c2-beacons.zeek
@load base/protocols/ssl
@load base/frameworks/notice

module NetTechHunt;

export {
    redef enum Notice::Type += {
        Direct_IP_TLS_Connection,
        High_Duration_C2_Channel
    };
}

event ssl_established(c: connection) {
    if ( ! c$ssl?$server_name && Site::is_local_addr(c$id$orig_h) && ! Site::is_local_addr(c$id$resp_h) ) {
        NOTICE([
            $note=Direct_IP_TLS_Connection,
            $conn=c,
            $msg=fmt("Outbound TLS without SNI from %s to direct IP %s:%s", c$id$orig_h, c$id$resp_h, c$id$resp_p),
            $identifier=cat(c$id$orig_h, c$id$resp_h)
        ]);
    }
}

event connection_state_remove(c: connection) {
    if ( c$duration > 1hr && Site::is_local_addr(c$id$orig_h) && ! Site::is_local_addr(c$id$resp_h) ) {
        NOTICE([
            $note=High_Duration_C2_Channel,
            $conn=c,
            $msg=fmt("Long-lived outbound flow (%s) %s -> %s:%s", c$duration, c$id$orig_h, c$id$resp_h, c$id$resp_p),
            $identifier=cat(c$id$orig_h, c$id$resp_h)
        ]);
    }
}
