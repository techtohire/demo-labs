#!/usr/bin/env bash
# Set up the bare git repository /srv/git/netops.git on `ci`, seed the initial
# baseline commit on `main` (router configs + approved Robot assurance suites),
# record /srv/deploy/last_good_rev and /srv/deploy/last_good_snapshot/, install
# the post-receive change-pipeline hook, and create /home/netops/netops-work.
set -euo pipefail

export PATH="/usr/local/bin:/usr/bin:/bin:${PATH:-}"
export NO_COLOR=1

LAB_DIR="${RF_LAB_DIR:-/home/netops/rf-lab}"
VENV_DIR="${RF_VENV_DIR:-${LAB_DIR}/.venv}"
REPO_DIR="${RF_REPO_DIR:-/srv/git/netops.git}"
DEPLOY_DIR="${RF_DEPLOY_ROOT:-/srv/deploy}"
WORK_DIR="${RF_WORK_DIR:-/home/netops/netops-work}"
BASELINE_DIR="${LAB_DIR}/devices/baseline"
SUITES_DIR="${LAB_DIR}/assurance/suites"
HOOKS_SRC_DIR="${LAB_DIR}/ci/hooks"
PIPELINE_PY="${LAB_DIR}/ci/pipeline.py"
FORCE=0

usage() {
    echo "Usage: $0 [--force]"
    echo "  --force  Remove and recreate ${REPO_DIR}, ${DEPLOY_DIR}, and ${WORK_DIR} cleanly."
}

for arg in "$@"; do
    case "${arg}" in
        --force) FORCE=1 ;;
        -h|--help) usage; exit 0 ;;
        *) echo "Unknown argument: ${arg}" >&2; usage; exit 2 ;;
    esac
done

echo "=== [1/6] Checking prerequisites ==="
for bin in git tar; do
    if ! command -v "${bin}" >/dev/null 2>&1; then
        echo "ERROR: Required binary '${bin}' not found in PATH." >&2
        exit 1
    fi
done

for vbin in "${VENV_DIR}/bin/python" "${VENV_DIR}/bin/robot" "${VENV_DIR}/bin/libdoc"; do
    if [[ ! -x "${vbin}" ]]; then
        echo "ERROR: Required venv binary missing: ${vbin} (run ci/install_venv.sh first)." >&2
        exit 1
    fi
done

for req in \
    "${BASELINE_DIR}/vyos-r1.set" \
    "${BASELINE_DIR}/vyos-r2.set" \
    "${BASELINE_DIR}/frr-core/frr.conf" \
    "${HOOKS_SRC_DIR}/post-receive" \
    "${PIPELINE_PY}"; do
    if [[ ! -f "${req}" ]]; then
        echo "ERROR: Required file missing: ${req}" >&2
        exit 1
    fi
done

if [[ ! -d "${SUITES_DIR}" ]] || ! compgen -G "${SUITES_DIR}/*.robot" >/dev/null; then
    echo "ERROR: No approved .robot suites found in ${SUITES_DIR}." >&2
    exit 1
fi

echo "=== [2/6] Preparing /srv/git and /srv/deploy ==="
sudo mkdir -p "$(dirname "${REPO_DIR}")" "${DEPLOY_DIR}/runs"
sudo chown -R netops:netops "$(dirname "${REPO_DIR}")" "${DEPLOY_DIR}"

if [[ "${FORCE}" -eq 1 ]]; then
    rm -rf "${REPO_DIR}" "${WORK_DIR}" \
        "${DEPLOY_DIR}/runs" \
        "${DEPLOY_DIR}/latest" \
        "${DEPLOY_DIR}/last_good_rev" \
        "${DEPLOY_DIR}/last_good_snapshot"
    mkdir -p "${DEPLOY_DIR}/runs"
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

echo "=== [3/6] Initializing bare repo ${REPO_DIR} and seeding baseline commit ==="
git init --bare -b main "${REPO_DIR}"

SEED_TMP="$(mktemp -d /tmp/netops-seed.XXXXXX)"
cleanup() {
    rm -rf "${SEED_TMP}"
}
trap cleanup EXIT

git clone "${REPO_DIR}" "${SEED_TMP}/repo" >/dev/null 2>&1
mkdir -p "${SEED_TMP}/repo/devices/frr-core" "${SEED_TMP}/repo/assurance/suites"

cp "${BASELINE_DIR}/vyos-r1.set" "${SEED_TMP}/repo/devices/vyos-r1.set"
cp "${BASELINE_DIR}/vyos-r2.set" "${SEED_TMP}/repo/devices/vyos-r2.set"
cp -a "${BASELINE_DIR}/frr-core/." "${SEED_TMP}/repo/devices/frr-core/"
cp "${SUITES_DIR}"/*.robot "${SEED_TMP}/repo/assurance/suites/"

cat > "${SEED_TMP}/repo/README.md" <<'EOF'
# NetOps Assurance Repository

Router configuration changes pushed to `main` are gated by the live Robot Framework
and Scrapli assurance pipeline in `post-receive`:

1. Pre-change snapshot and baseline Robot Framework assurance run.
2. Deployment of the pushed router configs to the live GNS3 routers over SSH.
3. Post-change Robot Framework assurance run against the live routers.
4. On any failing intent:
   - The local LLM reads Robot `output.xml` and explains the failure in plain English
     (without applying any change itself).
   - The pipeline automatically rolls back all routers to `/srv/deploy/last_good_snapshot`.
   - Robot Framework runs again to prove full recovery.
EOF

(
    cd "${SEED_TMP}/repo"
    git checkout -B main >/dev/null 2>&1
    git add -A
    git commit -m "Seed initial baseline router configs and approved Robot assurance suites"
    git push -u origin main
)

BASELINE_REV="$(git --git-dir="${REPO_DIR}" rev-parse refs/heads/main)"
echo "Seeded initial main commit: ${BASELINE_REV}"

echo "=== [4/6] Recording last_good_rev and last_good_snapshot ==="
printf '%s\n' "${BASELINE_REV}" > "${DEPLOY_DIR}/last_good_rev"
rm -rf "${DEPLOY_DIR}/last_good_snapshot"
mkdir -p "${DEPLOY_DIR}/last_good_snapshot/devices"
cp -a "${SEED_TMP}/repo/devices/." "${DEPLOY_DIR}/last_good_snapshot/devices/"

echo "=== [5/6] Installing post-receive hook ==="
install -m 0755 "${HOOKS_SRC_DIR}/post-receive" "${REPO_DIR}/hooks/post-receive"

echo "=== [6/6] Creating working clone at ${WORK_DIR} ==="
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
echo "Bare repo:          ${REPO_DIR}"
echo "Hook:               ${REPO_DIR}/hooks/post-receive"
echo "Working tree:       ${WORK_DIR}"
echo "Deploy root:        ${DEPLOY_DIR}"
echo "Last good rev:      ${BASELINE_REV}"
echo "Last good snapshot: ${DEPLOY_DIR}/last_good_snapshot"
