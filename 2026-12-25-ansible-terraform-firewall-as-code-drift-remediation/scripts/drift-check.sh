#!/usr/bin/env bash
# Scheduled Drift Detection Script (CI/Cron) — Exit Code 2 = Drift Detected!
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "=== Step 1: Run Firewall-as-Code Policy Guardrail ==="
python3 "${SCRIPT_DIR}/policy/validate_intent.py" "${SCRIPT_DIR}/policy/firewall-intent.yaml"

echo "=== Step 2: Run Terraform Detailed-Exitcode Drift Check ==="
cd "${SCRIPT_DIR}/terraform"
set +e
terraform plan -detailed-exitcode -input=false -lock=false -no-color
TF_EXIT=$?
set -e

if [[ "${TF_EXIT}" -eq 0 ]]; then
  echo "ZERO DRIFT: Cloud firewall policies match GitOps intent cleanly."
elif [[ "${TF_EXIT}" -eq 2 ]]; then
  echo "DRIFT DETECTED (exit code 2): Out-of-band console change found! Open remediation PR / alert SOC."
  exit 2
else
  echo "ERROR (exit code ${TF_EXIT}): Terraform plan failed."
  exit "${TF_EXIT}"
fi
