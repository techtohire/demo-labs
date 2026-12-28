# Smallstep step-ca v0.31.0 Private Enterprise PKI, ACME & Automated Short-Lived mTLS (GNS3 Lab)

**Category:** Network Security  
**Upstream Repository:** [smallstep/certificates](https://github.com/smallstep/certificates) (`9,187★` at discovery • `step-ca v0.31.0` + `step v0.31.1`)  
**GNS3 Project Name:** `ag-demo-smallstep-private-ca-acme-mtls`

## Overview & Why Smallstep step-ca Is Trending
[Smallstep `step-ca`](https://github.com/smallstep/certificates) (`9,187★`, actively updated daily) is the modern open-source **Private X.509 & SSH Certificate Authority and RFC 8555 ACME Server**. Instead of distributing fragile 10-year self-signed certificates or waiting days on manual ticket-based CSR signing, `step-ca` automates short-lived 24-hour TLS and mTLS certificates across internal enterprise networks with zero-downtime automated renewal!

## Topology Diagram
![Smallstep Private CA & mTLS GNS3 Topology](gns3/topology.png)

## Two Ways to Replicate

### Option A: Import Portable GNS3 Project
Import `gns3/smallstep-private-ca-acme-mtls.gns3project`, start all nodes, and run `python3 scripts/setup_lab.py`.

### Option B: Build From Scratch via GNS3 REST API
```bash
export GNS3_SERVER="http://127.0.0.1:3080"
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py | tee captures/verify-output.txt
```
Expected summary: `SUMMARY: 6/6 CHECKS PASSED`.  
When done, stop all nodes and close `ag-demo-smallstep-private-ca-acme-mtls` in GNS3.
