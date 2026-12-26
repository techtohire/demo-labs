# Practice Scripts — Multi-Cloud Firewall-as-Code with Terraform, Ansible & Automated Drift Remediation

This folder contains a validated multi-cloud Firewall-as-Code stack driven by a single YAML source of truth.

## Files

- `policy/firewall-intent.yaml`: Single Source of Truth rule catalog consumed by both Terraform (GCP + Azure) and Ansible (PAN-OS).
- `policy/validate_intent.py`: Pre-merge policy gate blocking `0.0.0.0/0` exposure on sensitive ports (`22`, `3389`, `445`, `5432`), duplicate priorities, invalid CIDRs, and rules missing SIEM logging.
- `terraform/versions.tf`, `variables.tf`, `main.tf`: Dynamically compiles `firewall-intent.yaml` via `yamldecode()` into BOTH `google_compute_network_firewall_policy_rule` and `azurerm_firewall_policy_rule_collection_group`.
- `ansible/reconcile_firewalls.yml`: Idempotent PAN-OS reconciliation playbook supporting `--check --diff` drift audits.
- `drift-check.sh`: Scheduled CI drift detector using `terraform plan -detailed-exitcode` (`0` = clean, `2` = drift detected).

## Offline Validation

```bash
python3 policy/validate_intent.py
cd terraform && terraform init -backend=false && terraform fmt -check -recursive && terraform validate
bash -n ../drift-check.sh
```
