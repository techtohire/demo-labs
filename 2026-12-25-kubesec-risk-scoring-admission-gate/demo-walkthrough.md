# Demo Walkthrough — ControlPlane Kubesec Risk-Scoring Admission Gate

## Opening CTA
Welcome everyone! Before we walk through this live GNS3 quantitative Kubernetes risk-scoring admission lab with ControlPlane Kubesec, check out our hands-on networking and cloud security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.

## Step-by-Step Live Demo Script
1. **3-Zone Architecture (`gns3/topology.png`):** Show `DevSecOps-Client` (`10.111.10.10/24`), `Edge-FRR-FW`, `Kubesec-Risk-Gate` (`172.16.111.10:8080`) running `controlplaneio/kubesec v2.15.0`, and `Prod-K8s-API` (`198.51.100.20:8080`).
2. **Prove Zero Direct API Bypass (`T1`):** Attempt direct `curl` to `198.51.100.20:8080` and inspect `Edge-FRR-FW` drop counters.
3. **Approve High-Score Hardened Pod (`T2`):** Submit `hardened-vault-proxy.yaml` -> scores `>= +5`, HTTP `200 APPROVED`.
4. **Block Negative-Score Critical Pod (`T3`):** Submit `bad-priv-sysadmin.yaml` (`privileged`, `SYS_ADMIN`, `hostNetwork`, `hostPID`) -> negative score blocked `HTTP 403`.
5. **Block Bare Under-Hardened Pod (`T4`):** Submit `bare-default-pod.yaml` -> score `0 < +5` blocked `HTTP 403`.
6. **Audit Ledger & Wire PCAP Proof (`T5` & `T6`):** Inspect `/v1/stats`, `/v1/applied`, and `captures/kubesec-gate.pcap`.

## Closing CTA
Thanks for watching! Explore all of our hands-on networking, cloud, and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.
