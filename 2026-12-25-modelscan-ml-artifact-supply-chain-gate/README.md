# ProtectAI ModelScan Air-Gapped ML Supply-Chain Gate

Watch the demo: https://www.youtube.com/watch?v=Te9iryMNBmg

## Overview
GNS3 Live Masterclass #200 — ProtectAI ModelScan ML Gate. Hands-on GNS3 live lab walkthrough covering AI Defensive Security with full automated verification and wire packet capture proof. A 4-node, 3-zone GNS3 network lab enforcing forced inline ML model serialization security scanning with ProtectAI ModelScan v0.8.8 (pickle / PyTorch / Keras / TensorFlow RCE protection) before any serialized model artifact can register in Prod-ML-Registry: direct registry bypass is dropped at the firewall, clean weights are approved (HTTP 200), and trojanized pickle models embedding posix.system and subprocess.Popen are blocked (HTTP 403).

Upstream GitHub Repository: https://github.com/protectai/modelscan

## Contents
- scripts/ — build_gns3_lab.py, setup_lab.py, verify.py
- configs/ — edge-fw-iptables.sh, modelscan_gate.py, prod_ml_registry.py
- gns3/ — modelscan-ml-artifact-supply-chain-gate.gns3, modelscan-ml-artifact-supply-chain-gate.gns3project, topology.json, topology.png
- demo-walkthrough.md
- modelscan-ml-artifact-supply-chain-gate-chapters.txt
- modelscan-ml-artifact-supply-chain-gate-youtube-description.txt
- README.md (this file)

These files accompany the video on the Network Technician channel.
