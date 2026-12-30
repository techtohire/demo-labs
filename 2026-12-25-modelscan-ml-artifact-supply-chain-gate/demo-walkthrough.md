# Demo Walkthrough — ProtectAI ModelScan Air-Gapped ML Supply-Chain Gate

## Opening CTA
Welcome everyone! Before we walk through this live GNS3 AI defensive security lab stopping malicious ML model serialization attacks, be sure to check out our hands-on networking and cloud security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.

## Step-by-Step Live Demo Script
1. **3-Zone AI Supply-Chain Architecture (`gns3/topology.png`):** Show `ML-DataScientist` (`10.106.10.10/24`), `Edge-FRR-FW`, `ModelScan-Gate` (`172.16.106.10:8080`) running `protectai/modelscan v0.8.8` air-gapped, and `Prod-ML-Registry` (`198.51.100.20:8080`).
2. **Prove Zero Direct Registry Bypass (`T1`):** Attempt direct `curl` from `ML-DataScientist` to `198.51.100.20:8080` and inspect `Edge-FRR-FW` drop counters.
3. **Approve Clean ML Weights (`T2`):** Upload `clean-weights.pkl` -> observe HTTP `200 APPROVED` and safe registration in `Prod-ML-Registry`.
4. **Block `posix.system` Pickle RCE (`T3`):** Upload `trojan-os-system.pkl` -> observe HTTP `403 MODELSCAN_UNSAFE_OPERATOR` blocking `posix.system` without ever deserializing or executing the payload.
5. **Block `subprocess.Popen` Exfiltration Pickle (`T4`):** Upload `trojan-popen.pkl` -> observe HTTP `403 MODELSCAN_UNSAFE_OPERATOR` blocking `subprocess.Popen`.
6. **Audit Ledger & Wire PCAP Proof (`T5` & `T6`):** Inspect `/v1/stats`, `/v1/models`, and `captures/modelscan-gate.pcap` proving zero trojanized model bytes ever crossed onto the production registry network.

## Closing CTA
Thanks for watching! Explore our full catalog of hands-on AI security, cloud, and networking courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.
