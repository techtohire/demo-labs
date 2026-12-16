## Lab site policy for Zeek listening on OVS SPAN/mirror interface (eth2).
## Loaded via: zeek -C -i eth2 /etc/zeek-lab/local.zeek

@load base/frameworks/logging
@load base/protocols/conn
@load base/protocols/dns
@load base/protocols/http
@load base/protocols/ssl
@load policy/protocols/conn/known-hosts
@load policy/protocols/conn/known-services
@load policy/protocols/ssl/validate-certs

# CRITICAL for OVS / virtio-net SPAN mirrored frames where TX checksum offload
# leaves partial TCP/UDP/IP checksums on the wire.
redef ignore_checksums = T;

# Keep standard Zeek TSV ASCII logs (natively consumed by RITA v5).
redef LogAscii::use_json = F;

# Keep single active log files in the live directory; rotation/snapshotting is
# controlled explicitly by run_zeek.sh for deterministic RITA imports and
# post-containment verification windows.
redef Log::default_rotation_interval = 0sec;

# Define branch LAN subnet as local_nets (RFC 1918 lab branch).
redef Site::local_nets += { 10.20.0.0/24 };

# Flush conn/http/dns logs frequently so live snapshots and post-firewall
# verification see new events within seconds.
event zeek_lab_flush()
    {
    Log::flush(Conn::LOG);
    Log::flush(HTTP::LOG);
    Log::flush(DNS::LOG);
    schedule 5sec { zeek_lab_flush() };
    }

event zeek_init()
    {
    schedule 5sec { zeek_lab_flush() };
    }
