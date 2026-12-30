# Demo Walkthrough — Fairwinds Polaris Air-Gapped K8s Security Audit Gate

## Opening CTA
Welcome everyone! Before we walk through this live GNS3 Kubernetes security admission lab, be sure to check out our hands-on networking and cloud security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.

## Step-by-Step Live Demo Script
1. **3-Zone Architecture (`gns3/topology.png`):** Introduce `Platform-Deployer` (`10.103.10.10/24`), `Edge-FRR-FW` enforcing strict L3/L4 isolation, `Polaris-Audit-Gate` (`172.16.103.10:8080`) running `FairwindsOps/polaris v10.2.9` air-gapped, and `Prod-K8s-Cluster` (`198.51.100.20:8080`).
2. **Prove Zero Direct Cluster Bypass (`T1`):** Attempt direct `curl` from `Platform-Deployer` to `198.51.100.20:8080` and verify `Edge-FRR-FW` drop counters increment.
3. **Approve Hardened Deployment (`T2`):** Submit `hardened-netmon.yaml` with `runAsNonRoot: true`, `readOnlyRootFilesystem: true`, `capabilities.drop: ["ALL"]`, and `hostNetwork: false` -> observe HTTP `200 APPROVED`.
4. **Block `hostNetwork` & `privileged` (`T3`):** Submit `bad-priv-hostnet.yaml` -> observe HTTP `403 POLARIS_DANGER_VIOLATION` listing `hostNetworkSet`, `privilegeEscalationAllowed`, and `runAsPrivileged`.
5. **Block `hostPID`, `hostIPC`, and `SYS_ADMIN` (`T4`):** Submit `bad-hostpid-root.yaml` -> observe HTTP `403` catching `hostPIDSet`, `hostIPCSet`, and `dangerousCapabilities`.
6. **Audit Stats & Wire PCAP Proof (`T5` & `T6`):** Show `/v1/stats`, `/v1/applied`, and `captures/polaris-gate.pcap` proving zero dangerous manifests ever touched the production cluster network.

## Closing CTA
Thanks for watching! Explore our full catalog of hands-on cloud, security, and networking courses on Udemy at https://www.udemy.com/user/ccai/ and learn more at https://www.techtohire.com/about.
