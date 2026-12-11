# Enterprise WAN Architecture Specification (Synthetic RFC 5737 Lab)

- Autonomous System: AS 65100 (HQ Core Edge)
- Primary Circuit (ISP-A): 10 Gbps MPLS on edge-rtr-01 interface xe-0/0/0 (198.51.100.0/30), BGP Local Preference 200.
- Secondary Circuit (ISP-B): 2 Gbps DIA + IPsec on edge-rtr-02 interface xe-0/0/1 (203.0.113.0/30), BGP Local Preference 100.
- Fast Failover Standard: Bidirectional Forwarding Detection (BFD) mandatory on both eBGP peers with 300ms minimum interval and multiplier 3 (900ms detection time).
- Management Loopbacks: edge-rtr-01 = 192.0.2.1/32, edge-rtr-02 = 192.0.2.2/32.
