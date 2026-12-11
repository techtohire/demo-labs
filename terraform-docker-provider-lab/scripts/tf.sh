#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TF_IMAGE="${TF_IMAGE:-hashicorp/terraform:1.9}"

if command -v terraform >/dev/null 2>&1; then
  cd "${REPO_ROOT}"
  exec terraform "$@"
fi

if ! command -v docker >/dev/null 2>&1; then
  echo "error: neither 'terraform' nor 'docker' is available on PATH" >&2
  exit 1
fi

DOCKER_GID="$(getent group docker | cut -d: -f3 || true)"
if [ -z "${DOCKER_GID}" ] && [ -S /var/run/docker.sock ]; then
  DOCKER_GID="$(stat -c '%g' /var/run/docker.sock)"
fi
USER_SPEC="$(id -u):${DOCKER_GID:-$(id -g)}"

docker_args=(
  run --rm
  -u "${USER_SPEC}"
  -e "HOME=/tmp"
  -v "${REPO_ROOT}:/workspace"
  -v "/var/run/docker.sock:/var/run/docker.sock"
  -w /workspace
)

if [ -n "${TF_IN_AUTOMATION:-}" ]; then
  docker_args+=(-e "TF_IN_AUTOMATION=${TF_IN_AUTOMATION}")
fi

exec docker "${docker_args[@]}" "${TF_IMAGE}" "$@"
