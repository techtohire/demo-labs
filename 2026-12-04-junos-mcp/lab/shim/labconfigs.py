# Baseline running configs for the two simulated Junos MX devices (set format,
# as `show configuration | display set` renders). RFC5737 addressing only.
# edge1 (mx-core-a) is compliant with the baseline standard; edge2 (mx-core-b)
# deviates (no eBGP auth/BFD, SSH open to any, no explicit discard+log term).

EDGE1 = """\
set version 23.4R2-S3.9
set system host-name mx-core-a
set interfaces ge-0/0/0 unit 0 description TRANSIT-A
set interfaces ge-0/0/0 unit 0 family inet address 198.51.100.1/30
set interfaces lo0 unit 0 family inet address 198.51.100.11/32
set interfaces lo0 unit 0 family inet filter input protect-re
set policy-options prefix-list BGP-PEERS 198.51.100.0/30
set protocols bgp group EXTERNAL type external
set protocols bgp group EXTERNAL local-as 64510
set protocols bgp group EXTERNAL peer-as 64512
set protocols bgp group EXTERNAL authentication-key "$9$8xmT3/tOIEcl1RSM8Xw"
set protocols bgp group EXTERNAL bfd-liveness-detection minimum-interval 300
set protocols bgp group EXTERNAL bfd-liveness-detection multiplier 3
set protocols bgp group EXTERNAL import BGP-IN
set protocols bgp group EXTERNAL export BGP-OUT
set protocols bgp group EXTERNAL neighbor 198.51.100.2 description TRANSIT-A
set firewall family inet filter protect-re term allow-bgp from source-prefix-list BGP-PEERS
set firewall family inet filter protect-re term allow-bgp from protocol tcp
set firewall family inet filter protect-re term allow-bgp from destination-port bgp
set firewall family inet filter protect-re term allow-bgp then accept
set firewall family inet filter protect-re term allow-ssh from source-address 203.0.113.0/24
set firewall family inet filter protect-re term allow-ssh from protocol tcp
set firewall family inet filter protect-re term allow-ssh from destination-port ssh
set firewall family inet filter protect-re term allow-ssh then accept
set firewall family inet filter protect-re term allow-icmp from protocol icmp
set firewall family inet filter protect-re term allow-icmp then accept
set firewall family inet filter protect-re term deny-all then count re-denied
set firewall family inet filter protect-re term deny-all then log
set firewall family inet filter protect-re term deny-all then discard
"""

EDGE2 = """\
set version 23.4R2-S3.9
set system host-name mx-core-b
set interfaces ge-0/0/0 unit 0 description TRANSIT-B
set interfaces ge-0/0/0 unit 0 family inet address 198.51.100.5/30
set interfaces lo0 unit 0 family inet address 198.51.100.12/32
set interfaces lo0 unit 0 family inet filter input protect-re
set policy-options prefix-list BGP-PEERS 198.51.100.4/30
set protocols bgp group EXTERNAL type external
set protocols bgp group EXTERNAL local-as 64510
set protocols bgp group EXTERNAL peer-as 64520
set protocols bgp group EXTERNAL import BGP-IN
set protocols bgp group EXTERNAL export BGP-OUT
set protocols bgp group EXTERNAL neighbor 198.51.100.6 description TRANSIT-B
set firewall family inet filter protect-re term allow-bgp from source-prefix-list BGP-PEERS
set firewall family inet filter protect-re term allow-bgp from protocol tcp
set firewall family inet filter protect-re term allow-bgp from destination-port bgp
set firewall family inet filter protect-re term allow-bgp then accept
set firewall family inet filter protect-re term allow-ssh from source-address 0.0.0.0/0
set firewall family inet filter protect-re term allow-ssh from protocol tcp
set firewall family inet filter protect-re term allow-ssh from destination-port ssh
set firewall family inet filter protect-re term allow-ssh then accept
set firewall family inet filter protect-re term allow-icmp from protocol icmp
set firewall family inet filter protect-re term allow-icmp then accept
"""

BY_HOST = {"198.51.100.11": ("mx-core-a", EDGE1), "198.51.100.12": ("mx-core-b", EDGE2)}
