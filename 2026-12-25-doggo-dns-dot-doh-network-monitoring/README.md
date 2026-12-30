# mr-karan/doggo v1.5.0 — Multi-Protocol UDP/TCP/DoH DNS Monitoring & Live Record-Drift Detection in GNS3

- **Featured Open-Source Project:** [mr-karan/doggo](https://github.com/mr-karan/doggo) (`v1.5.0`, **4,594★**)
- **Category:** Network Monitoring
- **Why It Matters:** `doggo` is a modern Go DNS client supporting UDP, TCP, DoT, and RFC 8484 DNS-over-HTTPS (DoH) with structured `--json` output — ideal for automated split-horizon DNS monitoring, DMARC TXT validation, and catching live DNS hijacking or record drift across segmented enterprise zones.

## Topology Diagram
![doggo DNS & DoH Monitoring Topology](gns3/topology.png)

## Replication Paths
- **Option A (Portable Archive):** Import `gns3/doggo-dns-dot-doh-network-monitoring.gns3project` in GNS3.
- **Option B (Automated API Build):**
  ```bash
  export GNS3_SERVER="http://127.0.0.1:3080"
  python3 scripts/build_gns3_lab.py
  python3 scripts/setup_lab.py
  python3 scripts/verify.py
  ```
