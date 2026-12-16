#!/usr/bin/env bash
# Set up the bare git compliance repository /srv/git/netops.git on `ci`,
# seed the initial baseline commit into `main`, install the pre-receive and
# post-receive hooks, and create the operator working clone /home/netops/netops-work.
set -euo pipefail

export PATH="/usr/local/bin:/usr/bin:/bin:${PATH:-}"

LAB_DIR="${OPA_LAB_DIR:-/home/netops/opa-lab}"
REPO_DIR="${OPA_REPO_DIR:-/srv/git/netops.git}"
DEPLOY_DIR="${OPA_DEPLOY_ROOT:-/srv/deploy}"
WORK_DIR="${OPA_WORK_DIR:-/home/netops/netops-work}"
BASELINE_DIR="${LAB_DIR}/devices/baseline"
POLICY_DIR="${LAB_DIR}/policy"
HOOKS_SRC_DIR="${LAB_DIR}/ci/hooks"
FORCE=0

usage() {
    echo "Usage: $0 [--force]"
    echo "  --force  Remove and recreate ${REPO_DIR} and ${WORK_DIR} cleanly."
}

for arg in "$@"; do
    case "${arg}" in
        --force) FORCE=1 ;;
        -h|--help) usage; exit 0 ;;
        *) echo "Unknown argument: ${arg}" >&2; usage; exit 2 ;;
    esac
done

echo "=== [1/5] Checking prerequisites ==="
for bin in git opa conftest python3; do
    if ! command -v "${bin}" >/dev/null 2>&1; then
        echo "ERROR: Required binary '${bin}' not found in PATH." >&2
        exit 1
    fi
done

for req in \
    "${BASELINE_DIR}/vyos-r1.set" \
    "${BASELINE_DIR}/vyos-r2.set" \
    "${BASELINE_DIR}/frr-core/frr.conf" \
    "${BASELINE_DIR}/frr-core/host.json" \
    "${HOOKS_SRC_DIR}/pre-receive" \
    "${HOOKS_SRC_DIR}/post-receive"; do
    if [[ ! -f "${req}" ]]; then
        echo "ERROR: Required file missing: ${req}" >&2
        exit 1
    fi
done

if ! compgen -G "${POLICY_DIR}/*.rego" >/dev/null; then
    echo "ERROR: No .rego policy files found in ${POLICY_DIR}." >&2
    exit 1
fi

echo "=== [2/5] Preparing /srv/git and /srv/deploy ==="
sudo mkdir -p "$(dirname "${REPO_DIR}")" "${DEPLOY_DIR}"
sudo chown -R netops:netops "$(dirname "${REPO_DIR}")" "${DEPLOY_DIR}"

if [[ "${FORCE}" -eq 1 ]]; then
    rm -rf "${REPO_DIR}" "${WORK_DIR}"
fi

if [[ -d "${REPO_DIR}" ]]; then
    echo "ERROR: ${REPO_DIR} already exists. Re-run with --force to recreate." >&2
    exit 1
fi

# Configure git identity for netops if not already set.
if [[ -z "$(git config --global user.name || true)" ]]; then
    git config --global user.name "NetOps Operator"
fi
if [[ -z "$(git config --global user.email || true)" ]]; then
    git config --global user.email "netops@lab.local"
fi
git config --global init.defaultBranch main

echo "=== [3/5] Initializing bare repo ${REPO_DIR} and seeding baseline commit ==="
git init --bare -b main "${REPO_DIR}"

SEED_TMP="$(mktemp -d /tmp/netops-seed.XXXXXX)"
cleanup() {
    rm -rf "${SEED_TMP}"
}
trap cleanup EXIT

git clone "${REPO_DIR}" "${SEED_TMP}/repo" >/dev/null 2>&1
mkdir -p "${SEED_TMP}/repo/devices/frr-core" "${SEED_TMP}/repo/policy"

cp "${BASELINE_DIR}/vyos-r1.set" "${SEED_TMP}/repo/devices/vyos-r1.set"
cp "${BASELINE_DIR}/vyos-r2.set" "${SEED_TMP}/repo/devices/vyos-r2.set"
cp "${BASELINE_DIR}/frr-core/frr.conf" "${SEED_TMP}/repo/devices/frr-core/frr.conf"
cp "${BASELINE_DIR}/frr-core/host.json" "${SEED_TMP}/repo/devices/frr-core/host.json"
if [[ -f "${BASELINE_DIR}/frr-core/daemons" ]]; then
    cp "${BASELINE_DIR}/frr-core/daemons" "${SEED_TMP}/repo/devices/frr-core/daemons"
fi

cp "${POLICY_DIR}"/*.rego "${SEED_TMP}/repo/policy/"

cat > "${SEED_TMP}/repo/README.md" <<'EOF'
# NetOps Compliance Repository

Router configuration changes pushed to `main` are automatically rendered to
normalized JSON and checked against OPA/Conftest policies in `pre-receive`.

- Non-compliant pushes are rejected before reaching the routers.
- Compliant pushes on `main` are deployed by `post-receive` and verified
  against live OSPF/BGP state, client reachability, and a fresh Conftest audit.
EOF

(
    cd "${SEED_TMP}/repo"
    git checkout -B main >/dev/null 2>&1
    git add -A
    git commit -m "Seed initial baseline router configs and approved OPA policies"
    git push -u origin main
)

echo "=== [4/5] Installing pre-receive and post-receive hooks ==="
install -m 0755 "${HOOKS_SRC_DIR}/pre-receive" "${REPO_DIR}/hooks/pre-receive"
install -m 0755 "${HOOKS_SRC_DIR}/post-receive" "${REPO_DIR}/hooks/post-receive"

echo "=== [5/5] Creating working clone at ${WORK_DIR} ==="
if [[ -d "${WORK_DIR}" ]]; then
    rm -rf "${WORK_DIR}"
fi
git clone "${REPO_DIR}" "${WORK_DIR}"
(
    cd "${WORK_DIR}"
    git checkout main >/dev/null 2>&1
    git log -1 --oneline
)

echo ""
echo "=== CI repository ready ==="
echo "Bare repo:    ${REPO_DIR}"
echo "Hooks:        ${REPO_DIR}/hooks/pre-receive, ${REPO_DIR}/hooks/post-receive"
echo "Working tree: ${WORK_DIR}"
echo "Deploy root:  ${DEPLOY_DIR}"
