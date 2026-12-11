# 2026-12-09 — Palo Alto PAN-OS + Multi-Tab LibreOffice Calc + Terraform Live Lab (v2)

End-to-end network security automation lab connecting a live Palo Alto Networks PAN-OS 11.0.2 firewall (`fw-edge-01`) in a 3-zone GNS3 topology (`untrust`, `dmz`, `trust`) with:
- Live firewall-to-spreadsheet import (`scripts/panos_to_ods.py`) generating a **7-tab LibreOffice Calc `.ods` workbook** (`Zones`, `Addresses`, `Address_Groups`, `Services`, `Service_Groups`, `Security_Rules`, `Dropdown_Lists`) with native OpenDocument Data Validation dropdowns
- Complete **brownfield Terraform adoption** (`PaloAltoNetworks/panos` v2) importing 9 pre-existing PAN-OS objects (4 addresses, 1 address group, 2 services, 1 service group, 1 security policy) via native declarative `import {}` blocks
- Cross-tab **Python guardrail compiler** (`scripts/ods_to_tf_v2.py`) verifying object/group referential integrity across all 6 tabs and rejecting unsafe `untrust -> trust` or wildcard `any` allow rules before Terraform runs
- Explicit PAN-OS XML API commit (`scripts/panos_commit.py`), live cross-zone dataplane traffic probes (`scripts/test_dataplane.py`), and out-of-band drift detection & remediation

> **Lab-only scope:** All IP addresses use RFC 5737 documentation ranges (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`) inside an isolated local GNS3 lab. No appliance images, credentials, or Terraform state files are included.

## Upstream Projects
- Palo Alto Networks Terraform Provider (`PaloAltoNetworks/panos`): https://github.com/PaloAltoNetworks/terraform-provider-panos
- HashiCorp Terraform: https://developer.hashicorp.com/terraform
- LibreOffice Calc: https://www.libreoffice.org/
- GNS3: https://github.com/GNS3/gns3-gui

## Lab Files Included
- `docker/Dockerfile` & `docker/lab_web.py` — Lightweight Alpine endpoints (`ext-client-01`, `dmz-web-01`, `corp-desktop-01`)
- `scripts/gns3_build_panos_lab_v2.py` — Builds the 3-zone GNS3 topology and VM-Series bootstrap ISO (requires your own PA-VM QCOW2 image in GNS3)
- `scripts/seed_brownfield_v2.py` — Seeds the 9-object brownfield baseline on `fw-edge-01`
- `scripts/panos_to_ods.py` — Queries live PAN-OS XML API and exports all zones, addresses, address groups, services, service groups, and security rules into a 7-tab `.ods` workbook with active dropdown validations
- `scripts/make_updated_ods.py` — Builds `firewall_inventory_updated.ods` (approved multi-tab workbook) and `firewall_inventory_bad.ods` (includes unsafe `CHG-1099` row for guardrail testing)
- `scripts/ods_to_tf_v2.py` — Parses all 6 tabs, validates cross-tab object/group integrity + security guardrails, and writes `terraform/generated_rules.auto.tfvars.json`
- `scripts/panos_commit.py`, `scripts/show_interfaces.py`, `scripts/test_dataplane.py` — Operational helpers for commit, policy testing, interface inspection, dataplane probes, and drift injection
- `sheets/` — Live-exported `firewall_inventory.ods`, approved `firewall_inventory_updated.ods`, and guardrail-test `firewall_inventory_bad.ods`
- `terraform/` — Complete `providers.tf`, `variables.tf`, `brownfield.tf`, `imports.tf`, `main.tf`, `outputs.tf`

## Step-by-Step Workflow (One Command at a Time)
```bash
# Export PAN-OS credentials via environment variables (never commit secrets)
export PANOS_HOSTNAME="192.0.2.50"
export PANOS_API_KEY="<your-lab-api-key>"
export TF_VAR_panos_hostname="$PANOS_HOSTNAME"
export TF_VAR_panos_api_key="$PANOS_API_KEY"

# 1. Import live PAN-OS brownfield config into a 7-tab LibreOffice Calc workbook
python3 scripts/panos_to_ods.py sheets/firewall_inventory.ods

# 2. Import all 9 existing brownfield PAN-OS objects into Terraform state
cd terraform
terraform init -no-color
terraform plan -no-color
terraform apply -auto-approve -no-color
terraform plan -no-color

# 3. Validate guardrail rejection and compile approved multi-tab workbook
python3 ../scripts/ods_to_tf_v2.py ../sheets/firewall_inventory_bad.ods ./generated_rules.auto.tfvars.json
python3 ../scripts/ods_to_tf_v2.py ../sheets/firewall_inventory_updated.ods ./generated_rules.auto.tfvars.json

# 4. Plan, apply, and commit to PAN-OS
terraform plan -no-color
terraform apply -auto-approve -no-color
python3 ../scripts/panos_commit.py commit

# 5. Verify live control plane, dataplane, and drift remediation
python3 ../scripts/panos_commit.py show-rules
python3 ../scripts/panos_commit.py policy-test
python3 ../scripts/test_dataplane.py
python3 ../scripts/panos_commit.py inject-drift
terraform plan -no-color -detailed-exitcode
terraform apply -auto-approve -no-color
python3 ../scripts/panos_commit.py commit
```
