#!/usr/bin/env bash
# Seed a clean Git-tracked NetOps IaC repository with 4 realistic bugs caught by pytest CI.
set -e
REPO="${1:-$HOME/opencode-netops-repo}"
rm -rf "$REPO" 2>/dev/null || true
mkdir -p "$REPO/ansible" "$REPO/templates" "$REPO/terraform" "$REPO/tests"
cd "$REPO"

cat > ansible/onboard_vlan.yml <<'YAML'
---
- name: Onboard VLAN 250 on Cisco IOSvL2
  hosts: cisco_switches
  gather_facts: false
  tasks:
    - name: Ensure VLAN 250 exists
      cisco.ios.ios_vlans:
        config:
          - vlan_id: "250a"
            name: APP-BILLING-PROD
          state: active
        state: merged
YAML

cat > templates/ospf_router.j2 <<'J2'
router ospf {{ ospf_pid }}
 router-id {{ router_id }}
 network {{ app_network }} 0.0.0.192 area 0
! Missing passive-interface for {{ subinterface }}
J2

cat > terraform/panos_policy.tf <<'HCL'
resource "panos_security_policy_group" "billing_prod" {
  vsys = "vsys1"

  rule {
    name                  = "allow-ext-to-billing-https"
    source_zones          = ["untrust"]
    source_addresses      = ["any"]
    destination_zones     = ["app-fabric"]
    destination_addresses = ["grp-app-billing-prod"]
    applications          = ["any"]
    services              = ["any"]
    action                = "allow"
    log_end               = true
  }
}
HCL

cat > tests/test_netops_ci.py <<'PY'
"""Automated NetOps + SecOps CI Gate for VLAN 250 Onboarding Repo."""
from pathlib import Path
import re
import yaml
from jinja2 import Template

ROOT = Path(__file__).resolve().parent.parent


def test_1_ansible_yaml_and_vlan_id():
    data = yaml.safe_load((ROOT / "ansible" / "onboard_vlan.yml").read_text())
    assert isinstance(data, list) and len(data) == 1
    task = data[0]["tasks"][0]
    cfg = task["cisco.ios.ios_vlans"]["config"][0]
    assert cfg["vlan_id"] == 250 and isinstance(cfg["vlan_id"], int), "vlan_id must be integer 250"
    assert cfg.get("state") == "active", "VLAN entry must set state: active inside config item"


def test_2_ospf_jinja2_wildcard_and_passive():
    tpl = Template((ROOT / "templates" / "ospf_router.j2").read_text())
    rendered = tpl.render(
        ospf_pid=1,
        router_id="192.0.2.11",
        app_network="198.51.100.128",
        subinterface="GigabitEthernet0/2.250",
    )
    assert "network 198.51.100.128 0.0.0.63 area 0" in rendered, "/26 wildcard mask must be 0.0.0.63"
    assert "passive-interface GigabitEthernet0/2.250" in rendered, "OSPF subinterface must be passive"


def test_3_terraform_least_privilege_https_rule():
    hcl = (ROOT / "terraform" / "panos_policy.tf").read_text()
    assert 'source_addresses      = ["ext-client-01"]' in hcl or 'source_addresses = ["ext-client-01"]' in re.sub(r"\s+=\s+", " = ", hcl), \
        "allow-ext-to-billing-https must restrict source_addresses to [\"ext-client-01\"], never [\"any\"]"
    assert 'services = ["svc-tcp-443"]' in re.sub(r"\s+=\s+", " = ", hcl), \
        "allow-ext-to-billing-https must restrict services to [\"svc-tcp-443\"], never [\"any\"]"


def test_4_terraform_explicit_admin_8080_deny_rule():
    hcl = (ROOT / "terraform" / "panos_policy.tf").read_text()
    norm = re.sub(r"\s+=\s+", " = ", hcl)
    assert 'name = "deny-ext-to-billing-admin"' in norm, "Missing explicit deny-ext-to-billing-admin rule"
    assert 'services = ["svc-tcp-8080"]' in norm, "Admin deny rule must match svc-tcp-8080"
    assert 'action = "deny"' in norm, "Admin rule action must be deny"
PY

cp "$HOME/opencode-netops-lab/opencode.json" "$REPO/opencode.json" 2>/dev/null || true

git init -q
git config user.name "Demo Engineer"
git config user.email "demo@lab.local"
git add -A
git commit -q -m "Initial broken VLAN 250 NetOps IaC commit (4 CI bugs)"
echo "BROKEN_REPO_READY at $REPO"
