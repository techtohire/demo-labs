#!/usr/bin/env bash
# run Checkov (deterministic rules) on a Terraform folder; print the pass/fail counts and the failed check IDs, one line each
D="$1"; cd "$HOME/iac-lab"
.venv/bin/checkov -d "$D" --framework terraform --compact --quiet --soft-fail > "out/checkov_$(basename "$D").txt" 2>&1
grep -m1 "Passed checks" "out/checkov_$(basename "$D").txt"
grep -E "^Check: " "out/checkov_$(basename "$D").txt" | cut -c1-118 | sort
