#!/usr/bin/env bash
set -euo pipefail

if [ "$#" -lt 1 ]; then
  echo "Usage: $0 <subdir> <terraform args...>" >&2
  echo "       $0 --version" >&2
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
TF_IMAGE="${TF_IMAGE:-docker.io/hashicorp/terraform:1.9}"

export NETBOX_SERVER_URL="${NETBOX_SERVER_URL:-http://127.0.0.1:8085}"
export NETBOX_API_TOKEN="${NETBOX_API_TOKEN:-0123456789abcdef0123456789abcdef01234567}"

mkdir -p "${ROOT_DIR}/.terraform-plugin-cache"

if [ "$1" = "--version" ] || [ "$1" = "-version" ] || [ "$1" = "version" ]; then
  if command -v terraform >/dev/null 2>&1; then
    exec terraform "$@"
  else
    exec docker run --rm \
      --network host \
      -u "$(id -u):$(id -g)" \
      -e HOME=/tmp \
      -v "${ROOT_DIR}:/workspace" \
      -w /workspace \
      "${TF_IMAGE}" "$@"
  fi
fi

SUBDIR="$1"
shift

if [ "$#" -lt 1 ]; then
  echo "Usage: $0 <subdir> <terraform args...>" >&2
  exit 1
fi

if command -v terraform >/dev/null 2>&1; then
  export TF_PLUGIN_CACHE_DIR="${TF_PLUGIN_CACHE_DIR:-${ROOT_DIR}/.terraform-plugin-cache}"
  if [[ "${SUBDIR}" = /* ]]; then
    TARGET_DIR="${SUBDIR}"
  else
    TARGET_DIR="${ROOT_DIR}/${SUBDIR}"
  fi
  exec terraform -chdir="${TARGET_DIR}" "$@"
else
  REL_SUBDIR="${SUBDIR#"${ROOT_DIR}/"}"
  REL_SUBDIR="${REL_SUBDIR#./}"
  exec docker run --rm \
    --network host \
    -u "$(id -u):$(id -g)" \
    -e HOME=/tmp \
    -e TF_PLUGIN_CACHE_DIR=/workspace/.terraform-plugin-cache \
    -e NETBOX_SERVER_URL \
    -e NETBOX_API_TOKEN \
    -v "${ROOT_DIR}:/workspace" \
    -w "/workspace/${REL_SUBDIR}" \
    "${TF_IMAGE}" "$@"
fi
