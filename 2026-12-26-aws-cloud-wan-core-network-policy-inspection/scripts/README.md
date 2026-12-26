# Practice Scripts — AWS Cloud WAN Core Network Policy, Segment Isolation & Centralized Inspection

This folder contains a validated AWS Cloud WAN Core Network Policy (`2021.12`), an offline policy guardrail validator, Terraform HCL (`hashicorp/aws`), and a 4-layer AWS CLI diagnostics script.

## Files

- `policy/core-network-policy.json`: Multi-region (`us-east-1`, `eu-west-1`) Cloud WAN policy defining `prod`, `dev`, and `shared` segments, `nfg-central-inspection` Network Function Group, `send-via` dual-hop east-west inspection + `send-to` internet egress inspection, and tag-driven attachment policies.
- `policy/validate_cwan_policy.py`: Offline policy guardrail validating unique edge ASNs, `require-attachment-acceptance=true` on `prod`, valid segment/NFG references, and unique attachment-policy rule numbers.
- `terraform/versions.tf`, `terraform/main.tf`: Provisions `aws_networkmanager_global_network`, `aws_networkmanager_core_network`, and attaches `core-network-policy.json`.
- `diagnostics.sh`: 4-layer `aws networkmanager` troubleshooting script checking LIVE policy version, attachment acceptance state, compiled per-edge segment route tables, and Inspection VPC `ApplianceModeSupport`.
