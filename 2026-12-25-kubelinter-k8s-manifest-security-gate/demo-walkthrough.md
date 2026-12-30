# Demo Walkthrough — StackRox KubeLinter Air-Gapped K8s Security Gate

## Opening CTA
Welcome everyone! Before we walk through this live GNS3 Kubernetes static security linting admission lab with StackRox KubeLinter, check out our hands-on networking and cloud security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.

## Step-by-Step Live Demo Script
1. **3-Zone Architecture (`gns3/topology.png`):** Show `GitOps-Pusher` (`10.109.10.10/24`), `Edge-FRR-FW`, `KubeLinter-Gate` (`172.16.109.10:8080`) running `stackrox/kube-linter v0.8.3` air-gapped, and `Prod-K8s-API` (`198.51.100.20:8080`).
2. **Prove Zero Direct API Bypass (`T1`):** Attempt direct `curl` from `GitOps-Pusher` to `198.51.100.20:8080` and verify `Edge-FRR-FW` drop counters.
3. **Approve Hardened Deployment (`T2`):** Submit `hardened-edge-gw.yaml` -> observe HTTP `200 APPROVED`.
4. **Block Privileged + `:latest` Tag (`T3`):** Submit `bad-priv-latest.yaml` -> observe HTTP `403 KUBELINTER_POLICY_VIOLATION` catching `privileged-container` and `latest-tag`.
5. **Block `hostNetwork` + Writable RootFS (`T4`):** Submit `bad-hostnet-rw.yaml` -> observe HTTP `403` catching `host-network` and `no-read-only-root-fs`.
6. **Audit Stats & WAN PCAP Proof (`T5` & `T6`):** Inspect `/v1/stats`, `/v1/applied`, and `captures/kubelinter-gate.pcap`.

## Closing CTA
Thanks for watching! Explore all of our hands-on cloud, security, and networking courses on Udemy at https://www.udemy.com/user/ccai/ and learn more at https://www.techtohire.com/about.
