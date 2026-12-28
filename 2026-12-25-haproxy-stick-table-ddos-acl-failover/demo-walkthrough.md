# Demo Walkthrough — HAProxy L7 Edge Defense: Stick-Table DDoS Rate Limit, ACLs & Live Failover

## Opening Reminder (Read to Viewers)
Welcome to Network Technician! Before we build a six-node routed GNS3 edge defense lab powered by HAProxy, block admin and SQL injection probes with Layer 7 ACLs, rate-limit an active HTTP flooder surgically per source IP using live stick-tables while benign users stay 200 OK, and prove automatic backend failover during a live server crash, be sure to check out our structured hands-on courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for additional engineering guides and career resources.

## Step-by-Step Live Lab Cues
1. **Build & Provision:** Run `python3 scripts/build_gns3_lab.py` and `python3 scripts/setup_lab.py` to launch `Client-Attacker` (`.10` + `.20`), `Edge-FRR-FW`, `HAProxy-Edge`, `Backend-A`, and `Backend-B`.
2. **ACLs & Surgical Stick-Table Flood Defense:** Run `python3 scripts/verify.py` to watch `/admin`, `/.env`, and SQLi get `403`, attacker `.10` get `429` inside `show table fe_edge`, and benign `.20` stay `200 OK`!
3. **Live Failover & Forensics:** Watch `Backend-A` crash, HAProxy mark `backend-a=DOWN` in ~2 seconds via active `/health`, and route 100% of requests to `Backend-B` — backed by `captures/haproxy-stats.csv`, `captures/haproxy-stick-table.txt`, and `captures/haproxy-edge-defense.pcap`.

## Closing Reminder (Read to Viewers)
Thank you for watching this live GNS3 HAProxy L7 Edge Defense masterclass! Be sure to explore our hands-on networking, cloud security, and automation courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for additional engineering guides and career resources.
