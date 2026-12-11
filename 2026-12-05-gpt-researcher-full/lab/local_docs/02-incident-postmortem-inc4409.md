# Incident Postmortem INC-4409: Primary WAN Brownout & Delayed Failover

- Incident ID: INC-4409
- Affected Router: edge-rtr-01 (192.0.2.1), interface xe-0/0/0 (ISP-A primary MPLS)
- Root Cause: Degraded SFP+ optic caused RX optical power to drop to -25.8 dBm with 480 CRC input errors per minute.
- Impact: Because BFD was accidentally omitted on the ISP-A eBGP session after a previous template update, traffic blackholed for 90 seconds (full BGP hold timer) until operators manually lowered Local Preference below 100 to drain AS 65100 traffic onto ISP-B.
- Corrective Action: Enforce BFD 300ms x 3 on all eBGP peer groups and add pre-change DOM optical power checks (alarm threshold -18.0 dBm).
