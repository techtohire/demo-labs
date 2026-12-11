#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TF="${REPO_ROOT}/scripts/tf.sh"
PREFIX="${TF_VAR_project_prefix:-tfdocker-lab}"

usage() {
  cat <<'EOF'
Usage: ./scripts/lab.sh <command> [args...]

Commands:
  init       Initialize Terraform and install the pinned Docker provider
  plan       Run terraform plan
  up         Initialize and apply the lab stack (-auto-approve)
  test       Run the end-to-end lifecycle verification suite
  down       Destroy all Terraform-managed lab resources (-auto-approve)
  clean      Destroy managed resources (if state exists) and remove local state/cache
  status     Show Terraform state and Docker resources matching tfdocker-lab-*
  fmt        Format Terraform files (passes extra args, e.g. fmt -check)
  validate   Validate Terraform configuration
EOF
}

cmd="${1:-}"
if [ -z "${cmd}" ]; then
  usage >&2
  exit 1
fi
shift

case "${cmd}" in
  init)
    "${TF}" init "$@"
    ;;
  plan)
    "${TF}" plan "$@"
    ;;
  up)
    "${TF}" init
    "${TF}" apply -auto-approve "$@"
    ;;
  test)
    exec "${REPO_ROOT}/tests/run-tests.sh" "$@"
    ;;
  down)
    "${TF}" destroy -auto-approve "$@"
    ;;
  clean)
    if [ -f "${REPO_ROOT}/terraform.tfstate" ]; then
      if [ ! -d "${REPO_ROOT}/.terraform" ]; then
        "${TF}" init
      fi
      "${TF}" destroy -auto-approve
    fi
    rm -rf "${REPO_ROOT}/.terraform"
    rm -f "${REPO_ROOT}"/terraform.tfstate "${REPO_ROOT}"/terraform.tfstate.* "${REPO_ROOT}"/*.tfplan
    echo "Cleaned local .terraform/, terraform.tfstate*, and *.tfplan artifacts."
    ;;
  status)
    echo "=== Terraform state ==="
    if [ -f "${REPO_ROOT}/terraform.tfstate" ] && [ -d "${REPO_ROOT}/.terraform" ]; then
      "${TF}" state list || true
      echo ""
      echo "=== Terraform outputs ==="
      "${TF}" output || true
    else
      echo "(no active local Terraform state)"
    fi
    echo ""
    echo "=== Docker containers (${PREFIX}-*) ==="
    docker ps -a --filter "name=^/${PREFIX}-" --format "table {{.Names}}\t{{.Status}}\t{{.Image}}\t{{.Ports}}"
    echo ""
    echo "=== Docker networks (${PREFIX}-*) ==="
    docker network ls --filter "name=^${PREFIX}-" --format "table {{.Name}}\t{{.Driver}}\t{{.Scope}}"
    echo ""
    echo "=== Docker volumes (${PREFIX}-*) ==="
    docker volume ls --filter "name=^${PREFIX}-" --format "table {{.Name}}\t{{.Driver}}"
    ;;
  fmt)
    "${TF}" fmt "$@"
    ;;
  validate)
    "${TF}" validate "$@"
    ;;
  -h|--help|help)
    usage
    ;;
  *)
    echo "error: unknown command '${cmd}'" >&2
    usage >&2
    exit 1
    ;;
esac
