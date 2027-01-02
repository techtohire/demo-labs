# NETCONF Automation with Python ncclient — Configure Cisco IOS XE Without the CLI

Watch the demo: https://www.youtube.com/watch?v=pqwc1RLAlRw

## Overview

NETCONF is how real network automation talks to devices: structured XML, real datastores, transactional changes. In this demo I use Python with ncclient against a live Cisco IOS XE router in GNS3. I connect and read the device's capabilities, pull the running configuration as XML, filter for exactly the interfaces I want, push a change with edit-config, and verify the result on the device itself. Every command runs live, and each NETCONF operation — hello, get-config, edit-config, commit — is explained as it happens.

## Contents

- `scripts/01_hello_capabilities.py`
- `scripts/02_get_config_full.py`
- `scripts/03_get_config_filter.py`
- `scripts/04_edit_config_commit.py`
- `scripts/05_verify_readback.py`
- `scripts/06_validate_error_and_rollback.py`
- `scripts/build_gns3_lab.py`
- `scripts/run_demo_steps.sh`
- `scripts/setup_lab.sh`
- `scripts/verify.py`
- `configs/iosxe-rtr01-running.cfg`
- `gns3/ncclient-netconf-iosxe-lab.gns3project`
- `gns3/topology.json`
- `ncclient-netconf-iosxe-lab-chapters.txt`
- `ncclient-netconf-iosxe-lab-youtube-description.txt`

These files accompany the video on the Network Technician channel.
