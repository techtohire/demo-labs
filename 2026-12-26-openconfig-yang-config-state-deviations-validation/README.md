# OpenConfig YANG Data Modeling Deep Dive: config/state Pattern, Vendor Deviations & Validation

Watch the demo: https://www.youtube.com/watch?v=XfEycfGXl0s

## Overview

Hands-on GNS3 live lab walkthrough covering Network Automation with full automated verification and wire packet capture proof. The lab covers the OpenConfig config/state pattern, vendor deviations and augments, gNMI capabilities and Set operations against dual Arista cEOS nodes, and pre-flight validation with pyang and yangson. Verification passed 6/6 checks, including live gNMI config-to-state convergence, read-only state rejection, and dual-cEOS eBGP established.

## Contents

- `scripts/` — GNS3 lab build and verification scripts
  - `scripts/build_gns3_lab.py`
  - `scripts/setup_lab.py`
  - `scripts/verify.py`
- `configs/` — device configs, the custom deviation module, YANG models, and the validation script
  - `configs/arista-ceos1.cfg`
  - `configs/arista-ceos2.cfg`
  - `configs/corp-ceos-interfaces-deviations.yang`
  - `configs/edge-fw-iptables.sh`
  - `configs/yang-validate.py`
  - `configs/models/` — OpenConfig, IETF, and IANA YANG models plus the custom deviation module
- `gns3/` — GNS3 project and topology files
  - `gns3/openconfig-yang-config-state-deviations-validation.gns3`
  - `gns3/openconfig-yang-config-state-deviations-validation.gns3project`
  - `gns3/topology.json`
  - `gns3/topology.png`
  - `gns3/topology.svg`
- `demo-walkthrough.md` — step-by-step lab walkthrough
- `openconfig-yang-config-state-deviations-validation-chapters.txt` — video chapters
- `openconfig-yang-config-state-deviations-validation-youtube-description.txt` — video description text

These files accompany the video on the Network Technician channel.
